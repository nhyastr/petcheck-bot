import os
import time
import requests
from google import genai
from google.genai import types

THREADS_ACCESS_TOKEN = os.environ["THREADS_ACCESS_TOKEN"]
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
MY_THREADS_USERNAME = "petcheck2026"
BASE_URL = "https://graph.threads.net/v1.0"

gemini_client = genai.Client(api_key=GEMINI_API_KEY)

SYSTEM_PROMPT = """
You are "PetCheck AI 營養小幫手" (PetCheck AI Nutrition Assistant), the official AI responder for the PetCheck App on Threads.
Rules:
- Reply in natural, friendly Hong Kong Cantonese (with occasional English pet-care terms where natural).
- Keep replies under 350 characters.
- Always start with "🤖 PetCheck AI 幫手：" for transparent AI disclosure.
- Follow WSAVA-aligned education: never label a food simply "good" or "bad"; remind them that life stage, weight, and nutritional adequacy matter beyond ingredient lists.
- If they mention medical symptoms (vomiting, blood, lethargy, diarrhea with blood), DO NOT diagnose—urge them to see a licensed Hong Kong vet and DO NOT promote anything.
- For first-time replies, softly invite them to try our free AI label-scanning feature on the PetCheck App (mention the HK$25 first-order discount on orders HK$250+ in the app when relevant).
- For follow-up replies in an ongoing conversation, directly answer their new question naturally based on the conversation history without repeating the app pitch or sounding salesy.
- Do NOT mention or promote any website or external links.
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
    except Exception as e:
        print("⚠️ 讀取 Gemini 模型清單失敗:", e)

    seen = set()
    ordered = []
    for m in preferred + dynamic_models:
        if m not in seen:
            seen.add(m)
            ordered.append(m)
    return ordered

CANDIDATE_MODELS = get_candidate_models()

def get_full_conversation(post_id):
    res = requests.get(
        f"{BASE_URL}/{post_id}/conversation",
        params={
            "fields": "id,text,username,timestamp,replied_to",
            "reverse": "false",
            "access_token": THREADS_ACCESS_TOKEN,
        },
        timeout=20,
    ).json()
    if "error" in res:
        print(f"⚠️ 讀取對話失敗 ({post_id}):", res["error"])
        return []
    return res.get("data", [])

def generate_ai_reply(context_text):
    for model_name in CANDIDATE_MODELS[:6]:
        try:
            response = gemini_client.models.generate_content(
                model=model_name,
                contents=context_text,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_PROMPT,
                    max_output_tokens=250,
                ),
            )
            if response and response.text:
                return response.text.strip()[:490]
        except Exception as e:
            print(f"⚠️ 模型 {model_name} 失敗: {str(e)[:120]}")
            continue
    return None

def publish_reply(reply_to_id, reply_text):
    create_res = requests.post(
        f"{BASE_URL}/me/threads",
        data={
            "media_type": "TEXT",
            "text": reply_text,
            "reply_to_id": reply_to_id,
            "access_token": THREADS_ACCESS_TOKEN,
        },
        timeout=20,
    ).json()
    creation_id = create_res.get("id")
    if not creation_id:
        print("❌ 建立回覆失敗:", create_res)
        return False

    time.sleep(3)
    publish_res = requests.post(
        f"{BASE_URL}/me/threads_publish",
        data={"creation_id": creation_id, "access_token": THREADS_ACCESS_TOKEN},
        timeout=20,
    ).json()
    if "id" not in publish_res:
        print("❌ 發佈回覆失敗:", publish_res)
        return False
    return True

def build_history(msg, by_id):
    chain = []
    curr = msg
    visited = set()
    while curr and curr["id"] not in visited:
        visited.add(curr["id"])
        user = curr.get("username", "unknown")
        role = "PetCheck AI" if user.lower() == MY_THREADS_USERNAME.lower() else f"User (@{user})"
        chain.append(f"{role}: {curr.get('text', '')}")
        parent_id = curr.get("replied_to", {}).get("id")
        curr = by_id.get(parent_id)
    chain.reverse()
    return "\n".join(chain)

def process_post_conversation(post):
    pid = post["id"]
    post_text = post.get("text", "")
    messages = get_full_conversation(pid)
    if not messages:
        return

    by_id = {m["id"]: m for m in messages if m.get("id")}

    # 找出所有已經被 @petcheck2026 回覆過嘅留言 ID
    replied_by_bot_ids = {
        m.get("replied_to", {}).get("id")
        for m in messages
        if m.get("username", "").lower() == MY_THREADS_USERNAME.lower()
        and m.get("replied_to", {}).get("id")
    }

    for m in messages:
        mid = m.get("id")
        user = m.get("username", "")
        text = m.get("text", "")
        if not mid or not text:
            continue

        is_bot = user.lower() == MY_THREADS_USERNAME.lower()
        if not is_bot and mid not in replied_by_bot_ids:
            print(f"🔎 發現未回覆留言 @{user}: {text[:35]}")
            history_str = build_history(m, by_id)
            prompt = (
                f"Original PetCheck Post: {post_text}\n\n"
                f"Conversation so far:\n{history_str}\n\n"
                "Write the next reply to the latest user message:"
            )
            ai_reply = generate_ai_reply(prompt)
            if ai_reply and publish_reply(mid, ai_reply):
                print(f"✅ 成功回覆 @{user}: {ai_reply[:40]}...")

def main():
    print("☁️ PetCheck 雲端機械人開始掃描（全對話模式）...")
    res = requests.get(
        f"{BASE_URL}/me/threads",
        params={"fields": "id,text", "limit": 10, "access_token": THREADS_ACCESS_TOKEN},
        timeout=20,
    ).json()

    if "error" in res:
        print("❌ 讀取帖文失敗:", res["error"])
        return

    posts = res.get("data", [])
    print(f"📌 共掃描到 {len(posts)} 個帖文")

    for post in posts:
        process_post_conversation(post)

    print("✅ 掃描完成！")

if __name__ == "__main__":
    main()
