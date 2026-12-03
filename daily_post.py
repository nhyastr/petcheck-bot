import os
import time
import random
import requests
from google import genai
from google.genai import types

THREADS_ACCESS_TOKEN = os.environ["THREADS_ACCESS_TOKEN"]
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
BASE_URL = "https://graph.threads.net/v1.0"

gemini_client = genai.Client(api_key=GEMINI_API_KEY)

TOPICS = [
    "破除迷思：點解『無穀物 Grain-Free』唔一定等於最健康（WSAVA 角度）",
    "奴才共鳴：主子揀飲擇食、聞兩下就走點算好",
    "實用貼士：幫貓狗轉新糧點樣避免軟便（循序漸進轉糧法）",
    "睇成份表教學：點解唔可以淨係睇包裝前面嘅宣傳字眼",
    "體重管理：點樣判斷屋企主子係咪過肥，揀糧要注意咩",
    "幼貓／老貓（或幼犬／老犬）唔同年齡階段嘅營養需要差異",
    "乾糧定濕糧好？點樣幫唔鍾意飲水嘅主子補水",
    "買糧前必睇：點樣用 PetCheck App 免費 AI 掃描成份表避免中伏",
]

SYSTEM_PROMPT = """
You are the social media manager for "PetCheck" (@petcheck2026) on Threads in Hong Kong.
Write ONE engaging Threads post in natural, friendly Hong Kong Cantonese (with occasional English pet-care terms where natural).
Rules:
- Keep it under 380 characters (Threads limit is 500).
- Target Hong Kong cat and dog owners aged 20-40.
- Follow WSAVA-aligned nutrition education (never label foods simply "good" or "bad"; emphasize life stage, weight, and balanced nutrition).
- NEVER give medical diagnosis or claim to cure diseases.
- End with an open question inviting owners to comment their pet's age/diet so the PetCheck AI helper can reply.
- Softly mention the PetCheck App's free AI label-scanning feature (and HK$25 off first orders HK$250+ when natural), with NO website links or URLs.
- Output ONLY the post text itself, no titles or explanations.
"""

def get_candidate_models():
    preferred = ["gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-2.5-flash", "gemini-2.0-flash"]
    skip_keywords = ("embedding", "image", "imagen", "veo", "tts", "audio", "aqa")
    dynamic_models = []
    try:
        for m in gemini_client.models.list():
            name = m.name.replace("models/", "")
            low = name.lower()
            if "gemini" in low and not any(k in low for k in skip_keywords):
                dynamic_models.append(name)
    except Exception:
        pass
    seen, ordered = set(), []
    for m in preferred + dynamic_models:
        if m not in seen:
            seen.add(m)
            ordered.append(m)
    return ordered

def generate_post():
    topic = random.choice(TOPICS)
    prompt = f"Write a fresh, engaging Hong Kong Cantonese Threads post about: {topic}"
    for model_name in get_candidate_models()[:6]:
        try:
            res = gemini_client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_PROMPT,
                    max_output_tokens=500,
                ),
            )
            if res and res.text:
                return res.text.strip()[:490]
        except Exception as e:
            print(f"⚠️ 模型 {model_name} 失敗: {str(e)[:100]}")
            continue
    return None

def publish_post(text):
    create_res = requests.post(
        f"{BASE_URL}/me/threads",
        data={
            "media_type": "TEXT",
            "text": text,
            "access_token": THREADS_ACCESS_TOKEN,
        },
        timeout=20,
    ).json()
    creation_id = create_res.get("id")
    if not creation_id:
        print("❌ 建立帖文失敗:", create_res)
        return False

    time.sleep(5)
    publish_res = requests.post(
        f"{BASE_URL}/me/threads_publish",
        data={"creation_id": creation_id, "access_token": THREADS_ACCESS_TOKEN},
        timeout=20,
    ).json()
    if "id" in publish_res:
        print("✅ 今日帖文已自動發佈:", text[:40])
        return True
    print("❌ 發佈帖文失敗:", publish_res)
    return False

def main():
    print("📝 開始生成今日 PetCheck 帖文...")
    post_text = generate_post()
    if not post_text:
        print("❌ 生成帖文失敗")
        return
    publish_post(post_text)

if __name__ == "__main__":
    main()
