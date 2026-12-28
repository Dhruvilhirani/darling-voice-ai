from ears import listen
from mouth import speak
from hands import open_app, search_web, get_time, save_note

speak("Ready! Tell me what to do, or say stop to exit.")

while True:
    command = listen()
    if not command:
        continue

    if "stop" in command or "exit" in command:
        speak("Goodbye!")
        break
    elif command.startswith("open "):
        app = command.replace("open ", "", 1)
        speak(open_app(app))
    elif "youtube" in command:
        query = command.replace("search youtube for", "").replace("youtube", "").strip()
        speak(search_web(query, site="youtube"))
    elif command.startswith("search "):
        query = command.replace("search ", "", 1)
        speak(search_web(query))
    elif "time" in command:
        speak(get_time())
    elif command.startswith("note "):
        speak(save_note(command.replace("note ", "", 1)))
    else:
        speak("I don't know that command yet. In Step 4, we will add an AI brain!")