"""tts_cache.py - 同一句話只合成一次的小快取（小滴家用語音助理）

用法：
    cache = TTSCache()
    key = (text, voice, rate, volume, pitch)   # 音色或語速改了，就是另一句
    audio = cache.get(key)
    if audio is None:
        audio = await synthesize(text)         # 換成自己的語音合成
        cache.put(key, audio)

只放記憶體，程式重開就清空。執行 `python tts_cache.py` 會跑自我檢查。
License: MIT
"""
from collections import OrderedDict
from threading import Lock


class TTSCache:
    def __init__(self, max_items=128, max_bytes=16 * 1024 * 1024):
        self.max_items = max_items
        self.max_bytes = max_bytes
        self._data = OrderedDict()
        self._size = 0
        self._lock = Lock()

    def get(self, key):
        with self._lock:
            audio = self._data.get(key)
            if audio is not None:
                self._data.move_to_end(key)   # 剛用過的排到最後，最晚被清掉
            return audio

    def put(self, key, audio):
        if not audio:                         # 合成失敗的空檔不存
            return
        with self._lock:
            self._size -= len(self._data.pop(key, b""))
            self._data[key] = audio
            self._size += len(audio)
            while len(self._data) > self.max_items or self._size > self.max_bytes:
                _, old = self._data.popitem(last=False)
                self._size -= len(old)


if __name__ == "__main__":
    c = TTSCache(max_items=2, max_bytes=10)
    c.put("a", b"123")
    c.put("b", b"456")
    assert c.get("a") == b"123"
    c.put("c", b"789")                        # 超過 2 句，最久沒用的 b 被清掉
    assert c.get("b") is None and c.get("a") and c.get("c")
    c.put("d", b"12345678")                   # 超過 10 bytes，舊的清到放得下
    assert c.get("d") and c.get("a") is None and c._size <= 10
    c.put("e", b"")
    assert c.get("e") is None
    c.put("d", b"1")                          # 同一句重存，大小要跟著改
    assert c._size == sum(len(v) for v in c._data.values())
    print("ok")
