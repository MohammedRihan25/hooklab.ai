"""
Auto-Pin Viral First Comment Engine for Prime Pulse Clips
Automatically crafts high-engagement question hooks and publishes them
as the creator's top-level comment immediately when a Short goes live.
"""

import random

def generate_viral_comment_hook(title="", source_creator=""):
    """Generates an irresistible debate or engagement question."""
    lower = (title + " " + source_creator).lower()

    if "speed" in lower:
        hooks = [
            "Who had the better reaction? Drop a ⚡ for Speed or 🐐 for Ronaldo below! 👇",
            "Did Speed actually go too far here? Be honest in the comments 😭👇",
            "Speed really thought he had it 💀 What would you have done here?",
            "Part 2 is dropping today at 4:30 PM IST! 🔔 Subscribe to Prime Pulse Clips so you don't miss it!"
        ]
    elif "ronaldo" in lower or "cr7" in lower:
        hooks = [
            "Is Cristiano Ronaldo the undisputed GOAT? Drop a 🐐 if you agree! ⚽👑",
            "Name ONE player with a colder aura than Ronaldo in this clip. I'll wait 👇",
            "Respect to Ronaldo for this moment ⚡ Drop your favorite CR7 memory below!",
            "Part 2 dropping today at 8:30 PM IST! 🔔 Subscribe for daily unfiltered clips!"
        ]
    elif "mrbeast" in lower or "beast" in lower:
        hooks = [
            "What would YOU do if MrBeast gave you this choice? 💰 Drop your answer below! 👇",
            "Be honest: would you have survived this challenge? 😱 Comment below!",
            "Next MrBeast challenge clip drops today at 4:30 PM IST! 🔔 Subscribe!"
        ]
    else:
        hooks = [
            "Did you expect that to happen at the end?! 💀 Comment below! 👇",
            "Rate this moment from 1 to 10 in the comments! 🔥",
            "Part 2 is releasing today at 4:30 PM IST! 🔔 Subscribe so you don't miss it!"
        ]

    return random.choice(hooks)

def post_first_comment(youtube_service, video_id, comment_text=None, title="", creator=""):
    """Posts top-level creator comment on the YouTube video."""
    if not youtube_service:
        print("[commenter] YouTube service not initialized.")
        return None

    if not comment_text:
        comment_text = generate_viral_comment_hook(title, creator)

    print(f"[commenter] Posting viral first comment to https://youtu.be/{video_id}:")
    print(f"            \"{comment_text}\"")

    try:
        body = {
            "snippet": {
                "videoId": video_id,
                "topLevelComment": {
                    "snippet": {
                        "textOriginal": comment_text
                    }
                }
            }
        }
        res = youtube_service.commentThreads().insert(part="snippet", body=body).execute()
        comment_id = res.get("id")
        print(f"[commenter] ✅ First comment posted successfully! (ID: {comment_id})")
        return {"success": True, "comment_id": comment_id, "text": comment_text}
    except Exception as e:
        print(f"[commenter WARNING] Could not post first comment: {e}")
        return {"success": False, "error": str(e)}

if __name__ == "__main__":
    print("Sample Hook:", generate_viral_comment_hook("IShowSpeed funny race"))
