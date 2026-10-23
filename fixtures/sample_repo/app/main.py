from app.loader import load_config


def start():
    config = load_config("settings.json")
    print("Starting with", config)