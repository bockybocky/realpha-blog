#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""舊手機陪讀：拍一張 -> 轉正 -> 請看圖模型判斷 -> 需要時用手機講一句話。

每執行一次就做一輪，交給工作排程器每 3 分鐘叫一次。
  python homework_watch.py             跑一輪（只在 WATCH_HOURS 時段內動作）
  python homework_watch.py --selftest  檢查判斷規則，看到 ok 就是通過

需要：pip install opencv-python numpy
      yunet.onnx（OpenCV Zoo 的 face_detection_yunet，放在同一個資料夾；沒有就固定轉 90 度）
設定全部走環境變數：
  CAM_URL      http://手機IP:8080/shot.jpg?key=通行碼
  VISION_URL   相容 OpenAI 格式、能看圖的服務，例如 http://127.0.0.1:1234/v1/chat/completions
  VISION_MODEL 模型名稱
  VISION_KEY   金鑰（本機模型可留空）
  PHONE_SSH    手機的 ssh 別名（手機裝 Termux 與 Termux:API）
  SAY          要講的那句話
  WATCH_HOURS  監看時段，預設 19:00-21:00
注意：VISION_URL 指到雲端，照片就會離開家裡。照片判斷完就丟，硬碟只留文字紀錄。
"""
import base64
import json
import os
import shlex
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
RECORDS, STATE = BASE / "records.jsonl", BASE / "state.json"
SAY_EVERY = 600      # 兩次提醒至少隔 10 分鐘
BLACK_EVERY = 1800   # 「看不到畫面」30 分鐘內只通知大人一次
BLACK_MEAN = 8.0     # 整張平均亮度低於這個值，當作鏡頭被遮住
LABELS = ("在看書", "在看別處", "沒人", "看不到")
QUESTION = (
    "這張照片裡的孩子現在是在看書或寫功課嗎？重點看眼神看向哪裡、頭的方向、手有沒有在寫。"
    "第一行只回四個詞其中一個：在看書、在看別處、沒人、看不到。第二行寫一句理由。"
)


def in_hours(now, span):
    start, end = span.split("-")
    return start <= now.strftime("%H:%M") < end


def parse(text):
    """第一行必須剛好是四個詞之一；其他一律當「看不到」，寧可安靜也不要冤枉孩子。"""
    lines = [x.strip() for x in text.strip().splitlines() if x.strip()]
    first = lines[0].strip("。.：: *") if lines else ""
    if first in LABELS:
        return first, " ".join(lines[1:])[:200]
    return "看不到", "模型回答格式不對：" + text.strip()[:80]


def decide(label, state, now):
    """回傳 (動作, 新狀態)。動作：say＝手機講話、tell＝通知大人、None＝安靜。"""
    state = dict(state)
    if label in ("在看別處", "沒人") and now - state.get("say", 0) >= SAY_EVERY:
        state["say"] = now
        return "say", state
    if label == "看不到" and now - state.get("tell", 0) >= BLACK_EVERY:
        state["tell"] = now
        return "tell", state
    return None, state


def upright(img):
    """手機直放時照片是躺的：四個方向各找一次臉，選臉最大的方向。"""
    import cv2
    turns = {90: cv2.ROTATE_90_CLOCKWISE, 270: cv2.ROTATE_90_COUNTERCLOCKWISE,
             0: None, 180: cv2.ROTATE_180}
    best, best_area = None, 0.0
    model = BASE / "yunet.onnx"
    for turn in turns.values():
        pic = img if turn is None else cv2.rotate(img, turn)
        if not model.exists():
            return pic
        h, w = pic.shape[:2]
        _, faces = cv2.FaceDetectorYN.create(str(model), "", (w, h), score_threshold=0.5).detect(pic)
        for f in faces if faces is not None else []:
            if float(f[2] * f[3]) > best_area:
                best, best_area = pic, float(f[2] * f[3])
    return best if best is not None else cv2.rotate(img, cv2.ROTATE_90_CLOCKWISE)


def look():
    import cv2
    import numpy as np
    raw = urllib.request.urlopen(os.environ["CAM_URL"], timeout=20).read()
    img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        return "看不到", "拿到的檔案打不開"
    if float(img.mean()) < BLACK_MEAN:
        return "看不到", "畫面全黑，鏡頭可能被遮住"
    ok, jpg = cv2.imencode(".jpg", upright(img))
    data = "data:image/jpeg;base64," + base64.b64encode(jpg.tobytes()).decode()
    body = {"model": os.environ["VISION_MODEL"], "messages": [{"role": "user", "content": [
        {"type": "text", "text": QUESTION}, {"type": "image_url", "image_url": {"url": data}}]}]}
    req = urllib.request.Request(os.environ["VISION_URL"], json.dumps(body).encode(), {
        "Content-Type": "application/json",
        "Authorization": "Bearer " + os.environ.get("VISION_KEY", "")})
    answer = json.load(urllib.request.urlopen(req, timeout=120))
    return parse(answer["choices"][0]["message"]["content"])


def say(text):
    cmd = "termux-tts-speak -l zh -n TW " + shlex.quote(text)
    subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10",
                    os.environ["PHONE_SSH"], cmd], check=True, timeout=60)


def main():
    now = datetime.now()
    if not in_hours(now, os.environ.get("WATCH_HOURS", "19:00-21:00")):
        return
    try:
        label, why = look()
    except Exception as e:  # 連不上手機或模型，都算看不到；網址含通行碼，只印錯誤種類
        label, why = "看不到", type(e).__name__
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    action, state = decide(label, state, time.time())
    with RECORDS.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"time": f"{now:%Y-%m-%d %H:%M:%S}", "label": label, "why": why,
                            "action": action}, ensure_ascii=False) + "\n")
    if action == "say":
        say(os.environ.get("SAY", "回來看書喔"))
    elif action == "tell":
        print("看不到畫面了，去看看手機：" + why)  # 接你自己的通知
    STATE.write_text(json.dumps(state), encoding="utf-8")  # 講成功才記時間


def selftest():
    assert parse("在看書\n低頭在寫") == ("在看書", "低頭在寫")
    assert parse("**在看別處**")[0] == "在看別處"
    assert parse("他沒有在看書")[0] == "看不到"
    assert parse("")[0] == "看不到"
    act, st = decide("在看別處", {}, 10000)
    assert act == "say"
    assert decide("沒人", st, 10599)[0] is None
    assert decide("沒人", st, 10600)[0] == "say"
    assert decide("在看書", {}, 10000)[0] is None
    act, st = decide("看不到", {}, 10000)
    assert act == "tell" and decide("看不到", st, 11799)[0] is None
    t = datetime(2026, 12, 27, 19, 0)
    assert in_hours(t, "19:00-21:00") and not in_hours(t.replace(hour=21), "19:00-21:00")
    print("ok")


if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else main()
