"""news.json 의 기사마다 MP3를 만든다. 화면이 꺼져도 재생되도록. (pip install edge-tts)"""
import asyncio
import hashlib
import json
import sys

import edge_tts

import build

AUDIO = build.OUT.parent / "audio"
MORNING = build.OUT.parent / "morning.mp3"
MORNING_PER_CATEGORY = 3
VOICES = {"ko": "ko-KR-SunHiNeural", "en": "en-US-JennyNeural"}


def script(item, category, first):
    """읽을 문장. 분야의 첫 기사 앞에는 분야 이름을 붙인다."""
    intro = f"{category} 뉴스. " if first and item["lang"].startswith("ko") else ""
    return f'{intro}{item["title"]}. {item["summary"]}'.strip()


async def make(text, voice, path, limit):
    async with limit:
        for attempt in (1, 2):
            try:
                part = path.with_suffix(".part")
                await asyncio.wait_for(edge_tts.Communicate(text, voice).save(str(part)), 60)
                part.replace(path)
                return True
            except Exception as error:
                if attempt == 2:
                    print("음성 생성 실패 -", error, file=sys.stderr)
                    return False
                await asyncio.sleep(3)


async def run(news):
    AUDIO.mkdir(exist_ok=True)
    limit = asyncio.Semaphore(4)
    jobs = []
    for category in news["categories"]:
        for number, item in enumerate(category["items"]):
            text = script(item, category["name"], number == 0)
            voice = VOICES[item["lang"][:2]]
            name = hashlib.sha1(f"{voice}{text}".encode()).hexdigest()[:16] + ".mp3"
            jobs.append((item, name, text, voice))

    async def one(item, name, text, voice):
        path = AUDIO / name
        if path.exists() or await make(text, voice, path, limit):
            item["audio"] = f"audio/{name}"

    await asyncio.gather(*(one(*job) for job in jobs))
    wanted = {job[1] for job in jobs}
    for old in AUDIO.iterdir():
        if old.name not in wanted:
            old.unlink()
    return sum("audio" in job[0] for job in jobs), len(jobs)


def morning_briefing(news):
    """분야별 앞 3건을 한 파일로 잇는다. 휴대폰 자동화(알람)가 이 파일을 재생한다."""
    # edge-tts 의 MP3는 형식이 모두 같아 이어 붙이기만 하면 된다.
    parts = [build.OUT.parent / item["audio"]
             for category in news["categories"]
             for item in category["items"][:MORNING_PER_CATEGORY] if "audio" in item]
    if parts:
        MORNING.write_bytes(b"".join(part.read_bytes() for part in parts))
    return len(parts)


def main():
    news = json.loads(build.OUT.read_text(encoding="utf-8"))
    made, total = asyncio.run(run(news))
    build.OUT.write_text(json.dumps(news, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"음성 {made}/{total}건")
    print(f"아침 브리핑 {morning_briefing(news)}건")


if __name__ == "__main__":
    main()
