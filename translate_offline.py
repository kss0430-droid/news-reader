"""영어로 남은 제목을 공개 번역 모델로 번역한다 (키·요청 제한 없음).

모델: facebook/nllb-200-distilled-600M (CC-BY-NC 4.0, 비상업용)
필요: pip install torch transformers sentencepiece
"""
import json
import sys

import build

MODEL = "facebook/nllb-200-distilled-600M"


def pending(news):
    return [i for c in news["categories"] for i in c["items"] if i["lang"].startswith("en")]


def load_translator():
    from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(MODEL, src_lang="eng_Latn")
    model = AutoModelForSeq2SeqLM.from_pretrained(MODEL)
    korean = tokenizer.convert_tokens_to_ids("kor_Hang")

    def translate(text):
        tokens = tokenizer(text, return_tensors="pt", truncation=True, max_length=200)
        output = model.generate(**tokens, forced_bos_token_id=korean, num_beams=4, max_length=200)
        return tokenizer.batch_decode(output, skip_special_tokens=True)[0].strip()

    return translate


def apply(items, translate):
    for item in items:
        title = translate(item["title"])
        if title:
            print(f'{item["title"]}  =>  {title}')
            item.update(title=title, original=item["title"], lang="ko-KR")


def main():
    news = json.loads(build.OUT.read_text(encoding="utf-8"))
    items = pending(news)
    if not items:
        print("번역할 제목이 없습니다.")
        return 0
    apply(items, load_translator())
    build.OUT.write_text(json.dumps(news, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"모델 번역 {len(items)}건")
    return 0


if __name__ == "__main__":
    sys.exit(main())
