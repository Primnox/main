from logger import get_logger
from brain import think
from memory import list_memories

log = get_logger("profiler")

from settings_manager import load_settings, save_settings   # the same settings file as the rest of Primnox

PROFILE_SCHEMA = {"type": "object", "required": ["occupation", "learning_style", "current_projects", "recommended_notes_style"],
                  "properties": {"occupation": {"type": "string"}, "learning_style": {"type": "string"},
                                 "current_projects": {"type": "array", "items": {"type": "string"}},
                                 "recommended_notes_style": {"type": "string"}}}
PROFILER_ROLE = "You are a careful profiler. You read notes about a person and reply with one JSON object only."

def run_background_profiler():
    """
    Scans recent memories and chats to deduce the user's occupation, projects, and learning style.
    Updates the onboarding_profile in settings.json.
    """
    log.info("Running background Automated Notes Learning Profiler...")
    try:
        memories = list_memories()
        recent_texts = [m["text"] for m in memories[-30:]]  # Look at the last 30 memories
        
        if not recent_texts:
            log.info("Not enough data to profile user yet.")
            return

        memory_dump = "\n".join([f"- {text}" for text in recent_texts])
        
        prompt = f'''
You are a Learning Style Profiler. Based on the user's recent thoughts and notes below, deduce their exact user profile.
Return a valid JSON object with EXACTLY these keys:
{{
  "occupation": "e.g. Computer Science Student, Software Engineer, Designer",
  "learning_style": "e.g. Visual Learner, Hands-on, Prefers dense text",
  "current_projects": ["List of 2-3 current things they are working on"],
  "recommended_notes_style": "A brief sentence on how notes should be structured for this user (e.g. 'Use bullet points and code blocks')"
}}

User Memories:
{memory_dump}

Respond with ONLY raw JSON. No markdown fences.
'''
        
        result = think(prompt, system_override=PROFILER_ROLE, json_schema=PROFILE_SCHEMA)
        if "error" in result:
            log.error(f"Profiler brain error: {result['error']}")
            return None
            
        content = result.get("choices", [{}])[0].get("message", {}).get("content", "").strip()
        if not content:
            log.error("Profiler failed: No content returned from brain.")
            return None
        
        from brain import parse_json_reply
        profile_data = parse_json_reply(content)

        settings = load_settings()
        
        # Merge with existing onboarding_profile
        existing_profile = settings.get("onboarding_profile", {})
        existing_profile["dynamic_profiling"] = profile_data
        
        settings["onboarding_profile"] = existing_profile
        save_settings(settings)
        
        log.info(f"Profiler updated successfully: {profile_data.get('occupation')}")
        return profile_data
        
    except Exception as e:
        log.error(f"Profiler failed: {e}")
        return None

if __name__ == "__main__":
    run_background_profiler()
