import sys
import json
import torch
import threading
import queue
import numpy as np

# 官方推薦的 pyservicemaker 綁定
from pyservicemaker import Pipeline, BatchMetadataOperator, Probe
from kafka import KafkaProducer

class KafkaFeatureExtractor(BatchMetadataOperator):
    def __init__(self, kafka_servers='10.28.203.47:9092', kafka_topic='reid_features_topic'):
        super().__init__()
        self.kafka_topic = kafka_topic
        
        # 建立 Kafka 背景非同步傳送 Queue
        self.kafka_queue = queue.Queue(maxsize=1000)
        self.kafka_thread = threading.Thread(target=self._kafka_worker, args=(kafka_servers,), daemon=True)
        self.kafka_thread.start()

    def _kafka_worker(self, kafka_servers):
        print(f"[Kafka] Connecting to {kafka_servers}...")
        try:
            producer = KafkaProducer(
                bootstrap_servers=kafka_servers,
                value_serializer=lambda v: json.dumps(v).encode('utf-8'),
                request_timeout_ms=5000,
                max_block_ms=5000,
                batch_size=1048576, # 適合傳送向量的大 batch
                linger_ms=10
            )
            print("[Kafka] Producer Connected Successfully!")
            
            # 先發送一筆測試訊息，確保 Kafka 真的能接收
            producer.send(self.kafka_topic, {"status": "INIT", "message": "DeepStream Reid Producer Connected Successfully!"})
            producer.flush()
            
            while True:
                record = self.kafka_queue.get()
                if record == "STOP":
                    print("[Kafka] Flushing and shutting down...")
                    producer.flush()
                    producer.close()
                    break
                producer.send(self.kafka_topic, record)
        except Exception as e:
            print(f"[Kafka Warning] Failed to connect or send: {e}")
            self.kafka_queue = None

    def handle_metadata(self, batch_meta):
        try:
            objects_found = 0
            persons_found = 0
            tensors_found = 0
            meta_types_seen = set() # 記錄我們看到了哪些 Meta ID
            
            for frame_meta in batch_meta.frame_items:
                stream_id = frame_meta.source_id
                frame_num = frame_meta.frame_number
                timestamp = frame_meta.ntp_timestamp # 推薦拿取 NTP 時間戳以便後端對齊
                
                for obj_meta in frame_meta.object_items:
                    objects_found += 1
                    # PeopleNet 的 class_id 0 為 Person
                    if obj_meta.class_id != 0:
                        continue
                    
                    persons_found += 1
                    obj_id = obj_meta.object_id
                    reid_vector = None
                    
                    # --- 策略 A: 掃描標準 Tensor 抽屜 ---
                    for tensor_meta in obj_meta.tensor_items:
                        tensor_output = tensor_meta.as_tensor_output()
                        if tensor_output:
                            for layer_name, tensor in tensor_output.get_layers().items():
                                torch_tensor = torch.utils.dlpack.from_dlpack(tensor)
                                # 增加防錯處理：確保拿到的確實是 Re-ID 向量(例如元素大於數十)
                                if torch_tensor.numel() > 10:
                                    tensors_found += 1
                                    reid_vector = torch_tensor.clone().detach().flatten()
                                    break

                    # --- 策略 B: 掃描特定 UserMeta (找尋被掛在 ID 17 的資料) ---
                    if reid_vector is None:
                        # 傳入 17 (NVDS_REID_IND) 進行尋找
                        for user_meta in obj_meta.user_meta_items(17):
                            meta_types_seen.add(17)
                            # 如果 ServiceMaker 沒有自動解析該 struct，需透過 pyds / ctypes 取出
                            print(f"[Debug] Found UserMeta(17) on Object {obj_id}, need ctypes mapping for NvDsReidTensorBatch.")
                            # TODO: 增加轉換邏輯，或保留佔位符供未來串接 C API

                    # 如果成功拿到特徵，封裝成 JSON 並推送到 Kafka
                    if reid_vector is not None:
                        record = {
                            "stream_id": stream_id,
                            "frame_num": frame_num,
                            "timestamp": timestamp,
                            "object_id": obj_id,
                            "class_id": obj_meta.class_id,
                            "bbox": {
                                "left": float(obj_meta.rect_params.left),
                                "top": float(obj_meta.rect_params.top),
                                "width": float(obj_meta.rect_params.width),
                                "height": float(obj_meta.rect_params.height)
                            },
                            "reid_features": reid_vector.cpu().numpy().tolist() # 轉為 list 供 JSON 序列化
                        }

                        if self.kafka_queue is not None:
                            try: 
                                self.kafka_queue.put(record, block=False)
                            except queue.Full: 
                                pass 
            
            # --- 關鍵除錯輸出 ---
            if objects_found > 0:
                print(f"[Debug] 影格:{frame_num if 'frame_num' in locals() else 'N/A'} | 物件:{objects_found} | 目標(人):{persons_found} | Tensor數量:{tensors_found}")
                if tensors_found == 0 and len(meta_types_seen) > 0:
                    print(f"      !!! 注意：未發現 Tensor，但偵測到其他 Meta ID: {meta_types_seen}")
                    if 17 in meta_types_seen:
                        print("      >>> 發現 ID 17 (Re-ID Meta)! 代表 Tracker 有輸出，需找其他提取方式。")

        except Exception as e:
            print(f"[Probe Error] Failed in handle_metadata: {e}")

def main():
    if len(sys.argv) < 2:
        print("Usage: python3 cross_camera_reid.py <input_uri>")
        sys.exit(1)
        
    input_uri = sys.argv[1]

    pipeline = Pipeline("headless-reid-extractor")
    
    # 1. 建立影像來源 (測試時將同一 URI 模擬為多路串流)
    pipeline.add("nvurisrcbin", "src0", {"uri": input_uri})
    pipeline.add("nvurisrcbin", "src1", {"uri": input_uri})
    
    # 2. 建立 Muxer
    pipeline.add("nvstreammux", "mux", {
        "batch-size": 2, 
        "width": 1920, 
        "height": 1080, 
        "nvbuf-memory-type": 3 
    })
    
    # 3. 建立推論與追蹤元件
    pipeline.add("nvinfer", "pgie", {"config-file-path": "pgie_config.yml"})

    # Tracker 負責給予 Object_ID
    pipeline.add("nvtracker", "tracker", {
        "ll-config-file": "tracker_config.yml",
        "ll-lib-file": "/opt/nvidia/deepstream/deepstream/lib/libnvds_nvmultiobjecttracker.so"
    })

    # 3.5 新增 SGIE 作為 ReID 特徵提取器
    # 它會針對前面的 Bounding Box 做切割並跑一次 ReID 神經網路，然後把 Tensor 保存在 tensor_items
    pipeline.add("nvinfer", "sgie_reid", {"config-file-path": "sgie_reid_config.yml"})

    # 4. 終點輸出 (fakesink)：不渲染、不存檔，讓 GPU 狂奔
    pipeline.add("fakesink", "sink", {
        "sync": 0  # 設為 0 會以 GPU 最大效能狂跑，不限制在影片本身的 FPS
    })
    
    # 5. 串接 Pipeline
    pipeline.link(("src0", "mux"), ("", "sink_%u"))
    pipeline.link(("src1", "mux"), ("", "sink_%u"))
    pipeline.link("mux", "pgie", "tracker", "sgie_reid", "sink")
    
    # 6. 掛載探針在 sgie_reid 元件的 src pad，確保所有 Meta 都封裝完成
    extractor = KafkaFeatureExtractor()
    pipeline.attach("sgie_reid", Probe("reid_probe", extractor), "src")
    
    print("🚀 Starting Headless Feature Extraction Pipeline...")
    print("Press Ctrl+C to stop.")
    
    pipeline.start().wait()

    # 安全關閉背景 Kafka
    if extractor.kafka_queue:
        extractor.kafka_queue.put("STOP")
        extractor.kafka_thread.join(timeout=5)

if __name__ == "__main__":
    main()

