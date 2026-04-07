from kafka import KafkaConsumer
import json

def main():
    print("準備連接 Kafka...")
    consumer = KafkaConsumer(
        'reid_features_topic',  # 對應程式碼中的 Topic
        bootstrap_servers=['10.28.203.47:9092'],
        auto_offset_reset='latest',  # 只看最新收到的訊息 (若要看舊的改為 'earliest')
        value_deserializer=lambda m: json.loads(m.decode('utf-8'))
    )
    
    print("連接成功！開始監聽 reid_features_topic 的訊息...")
    try:
        for message in consumer:
            data = message.value
            print(f"收到資訊 - Stream ID: {data.get('stream_id')}, 影格: {data.get('frame_num')}, 物件 ID: {data.get('object_id')}")
            # print(data) # 如果你想看包含特徵(features)的完整長 JSON，可以取消註解這行
    except KeyboardInterrupt:
        print("停止監聽")

if __name__ == "__main__":
    main()