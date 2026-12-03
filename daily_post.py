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
    "奴才共鳴：貓主子揀飲擇食、聞兩下就走嘅搞笑日常",
    "實用貼士：幫貓狗轉新糧點樣避免軟便（循序漸進轉糧法）",
    "睇成份表冷知識：點解唔可以淨係睇包裝前面嘅宣傳字眼",
    "體重管理冷知識：點樣用手摸肋骨判斷屋企主子係咪過肥",
    "幼貓／老貓唔同年齡階段嘅飲食趣事同需要",
    "乾糧定濕糧好？點樣呃唔鍾意飲水嘅貓主子多飲兩啖水",
    "零食小知識：點解狗狗每日零食熱量唔好超過總熱量 10%",
    "搞笑分享：狗狗同貓咪對食物嘅奇怪癖好（例如一定要人陪住食）",
]

SYSTEM_PROMPT = """
You are the community writer for "@petcheck2026" on Threads in Hong Kong.
Write ONE engaging, fun, or educational Threads post in natural, friendly Hong Kong Cantonese (with occasional English pet-care terms where natural).
Rules:
- Keep it under 380 characters (Threads limit is 500).
- Focus 100% on interesting pet nutrition facts, myth-busting, or relatable/funny Hong Kong cat & dog owner moments.
- Follow WSAVA-aligned nutrition education (never label foods simply "good" or "bad"; emphasize life stage, weight, and balanced nutrition).
- NEVER give medical diagnosis or claim to cure diseases.
- STRICTLY NO ADVERTISING: Do NOT mention any app, label-scanning feature, discounts, prices, websites, or promotional pitches in the post. Keep it purely organic and authentic.
- End with a casual, fun open question to encourage Hong Kong pet owners to share their stories or ask questions in the comments.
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
    prompt = f"Write a fresh, fun, non-promotional Hong Kong Cantonese Threads post about: {topic}"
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
                return res.text.strip()[:490], topic
        except Exception as e:
            print(f"⚠️ 模型 {model_name} 失敗: {str(e)[:100]}")
            continue
    return None, topic

def get_random_pet_image(topic):
    is_cat = "貓" in topic and "狗" not in topic
    is_dog = ("狗" in topic or "犬" in topic) and "貓" not in topic
    choice = "cat" if is_cat else ("dog" if is_dog else random.choice(["cat", "dog"]))

    try:
        if choice == "cat":
            res = requests.get("https://api.thecatapi.com/v1/images/search?mime_types=jpg,png", timeout=10).json()
            if res and isinstance(res, list) and "url" in res[0]:
                return res[0]["url"]
        else:
            res = requests.get("https://dog.ceo/api/breeds/image/random", timeout=10).json()
            if res and res.get("status") == "success":
                return res["message"]
    except Exception as e:
        print(f"⚠️ 拎免費寵物圖失敗: {e}")
    return None

def publish_post_with_image(text, image_url):
    print(f"🖼️ 準備發佈附圖帖文: {image_url}")
    create_res = requests.post(
        f"{BASE_URL}/me/threads",
        data={
            "media_type": "IMAGE",
            "image_url": image_url,
            "text": text,
            "access_token": THREADS_ACCESS_TOKEN,
        },
        timeout=25,
    ).json()
    creation_id = create_res.get("id")
    if not creation_id:
        print("❌ 建立附圖帖文失敗，降級純文字:", create_res)
        return publish_pure_text_post(text)

    time.sleep(8)
    publish_res = requests.post(
        f"{BASE_URL}/me/threads_publish",
        data={"creation_id": creation_id, "access_token": THREADS_ACCESS_TOKEN},
        timeout=20,
    ).json()
    if "id" in publish_res:
        print("✅ 今日附圖帖文已自動發佈！")
        return True
    print("❌ 發佈附圖帖文失敗，降級純文字:", publish_res)
    return publish_pure_text_post(text)

def publish_pure_text_post(text):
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
        print("❌ 建立純文字帖文失敗:", create_res)
        return False

    time.sleep(5)
    publish_res = requests.post(
        f"{BASE_URL}/me/threads_publish",
        data={"creation_id": creation_id, "access_token": THREADS_ACCESS_TOKEN},
        timeout=20,
    ).json()
    if "id" in publish_res:
        print("✅ 今日純文字帖文已發佈:", text[:40])
        return True
    print("❌ 發佈純文字帖文失敗:", publish_res)
    return False

def main():
    print("📝 開始生成今日 PetCheck 帖文...")
    post_text, topic = generate_post()
    if not post_text:
        print("❌ 生成帖文失敗")
        return

    image_url = get_random_pet_image(topic)
    if image_url:
        publish_post_with_image(post_text, image_url)
    else:
        publish_pure_text_post(post_text)

if __name__ == "__main__":
    main()
