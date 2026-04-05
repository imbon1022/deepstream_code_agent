import os
import torch
import numpy as np
from pyservicemaker import Pipeline, BatchMetadataOperator, Probe, osd

class ReIDMatcher(BatchMetadataOperator):
    def __init__(self):
        super().__init__()
        # 存放每個 Stream 當前對象的 Re-ID 特徵 (格式: {stream_id: {global_id: feature_array}})
        self.features = {0: {}, 1: {}}
        self.match_threshold = 0.8
        self.matched_pairs = set()

    def handle_metadata(self, batch_meta):
        # 使用 .frame_items() 迭代器模式
        for frame_meta in batch_meta.frame_items():
            stream_id = frame_meta.source_id
            
            # 使用 .object_items() 迭代器模式
            for obj_meta in frame_meta.object_items():
                # 假設 Person 的 class_id = 0 (依據您的 YOLO 模型定義)
                if obj_meta.class_id != 0:
                    continue
                
                global_id = obj_meta.object_id
                reid_array = None
                
                # 從 object 的 tensor_items() 中讀取 Tracker 輸出的 Re-ID Tensor
                for tensor_meta in obj_meta.tensor_items():
                    tensor_output = tensor_meta.as_tensor_output()
                    if tensor_output:
                        layers = tensor_output.get_layers()
                        for layer_name, tensor in layers.items():
                            if 'reid' in layer_name.lower() or 'embedding' in layer_name.lower():
                                # 轉換 DLPack 為 PyTorch Tensor，保留於 GPU 上並複製 (clone) 以避免底層記憶體被釋放
                                reid_tensor = torch.utils.dlpack.from_dlpack(tensor)
                                reid_array = reid_tensor.clone().flatten()
                                break
                    if reid_array is not None:
                        break
                
                if reid_array is not None:
                    # 更新本幀的該物件特徵至暫存
                    self.features[stream_id][global_id] = reid_array

                    # 與另一條 Stream 流歷來的特徵進行比對
                    other_stream = 1 if stream_id == 0 else 0
                    best_match_id = None
                    best_score = -1.0

                    for other_id, other_feat in self.features[other_stream].items():
                        # 使用 PyTorch 在 GPU 原生計算餘弦相似度
                        score = torch.nn.functional.cosine_similarity(
                            reid_array.unsqueeze(0), other_feat.unsqueeze(0)
                        ).item()
                        
                        if score > best_score:
                            best_score = score
                            best_match_id = other_id

                    # 大於閾值時，認定為同一人物
                    if best_score > self.match_threshold:
                        # 避免終端機重複印出相同的匹配洗版
                        pair = tuple(sorted([global_id, best_match_id]))
                        if pair not in self.matched_pairs:
                            print(f"Match Found: Stream 0 (ID: {pair[0]}) is the same person as Stream 1 (ID: {pair[1]})")
                            self.matched_pairs.add(pair)
                        
                        # 畫面疊加(OSD 文字)，展示配對的 ID
                        display_meta = batch_meta.acquire_display_meta()
                        text = osd.Text()
                        text.display_text = f"Sim to ID {best_match_id} ({best_score:.2f})".encode('ascii')
                        
                        text.x_offset = int(obj_meta.rect_params.left)
                        text.y_offset = max(0, int(obj_meta.rect_params.top - 20))
                        text.font.name = osd.FontFamily.Serif
                        text.font.size = 12
                        text.font.color = osd.Color(0.0, 1.0, 0.0, 1.0) # 綠色字體
                        text.set_bg_color = True
                        text.bg_color = osd.Color(0.0, 0.0, 0.0, 1.0)
                        
                        display_meta.add_text(text)
                        frame_meta.append(display_meta)

def main():
    # 建立 Pipeline 實體
    pipeline = Pipeline("cross-camera-reid")
    
    # 1. 建立雙路徑源
    pipeline.add("nvurisrcbin", "src0", {"uri": "file:///path/to/videoA.mp4"})
    pipeline.add("nvurisrcbin", "src1", {"uri": "file:///path/to/videoB.mp4"})
    
    # 2. 建立 batching Muxer，並強制設定使用 NVMM
    pipeline.add("nvstreammux", "mux", {
        "batch-size": 2, 
        "width": 1920, 
        "height": 1080, 
        "nvbuf-memory-type": 3
    })
    
    # 3. 綁定 PGIE 實體
    pipeline.add("nvinfer", "pgie", {"config-file-path": "pgie_config.yml"})
    
    # 4. 建立 Tracker
    pipeline.add("nvtracker", "tracker", {
        "ll-config-file": "tracker_config.yml",
        "ll-lib-file": "/opt/nvidia/deepstream/deepstream/lib/libnvds_nvmultiobjecttracker.so"
    })
    
    # 5. Tiler 並排水平合併畫面
    pipeline.add("nvmultistreamtiler", "tiler", {
        "rows": 1, 
        "columns": 2, 
        "width": 1920, 
        "height": 540
    })
    
    # 6. OSD 與 Sink，根據要求 Sink 需含有 `async=0` 避免 deadlock
    pipeline.add("nvosd", "osd")
    pipeline.add("nveglglessink", "sink", {"async": 0})
    
    # 7. 串接 Pipeline。動態來源 Mux 利用規定的 "sink_%u" 描述
    pipeline.link(("src0", "mux"), ("", "sink_%u"))
    pipeline.link(("src1", "mux"), ("", "sink_%u"))
    pipeline.link("mux", "pgie", "tracker", "tiler", "osd", "sink")
    
    # 8. 掛載 Metadata 識別探針，為避免掛於 Sink 引發問題，我們附著在 osd 元件上
    pipeline.attach("osd", Probe("reid_matcher", ReIDMatcher()))
    
    print("啟動 Multi-Camera Re-ID Pipeline ...")
    pipeline.start().wait()

if __name__ == "__main__":
    main()
