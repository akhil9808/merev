import json
import os
from datetime import datetime
from config import get_log_path


class Logger:
    def __init__(self):
        if not os.path.exists(get_log_path()):
            with open(get_log_path(), "w") as f:
                json.dump([], f)

    def log(self, user_input, response):
        try:
            # Load existing logs safely
            if os.path.exists(get_log_path()):
                with open(get_log_path(), "r") as f:
                    try:
                        logs = json.load(f)
                    except:
                        logs = []
            else:
                logs = []

            # Append new log
            logs.append({
                "timestamp": str(datetime.now()),
                "user": user_input,
                "nexora": response
            })

            # Save back
            with open(get_log_path(), "w") as f:
                json.dump(logs, f, indent=4)

        except Exception as e:
            print(f"[Logger Error]: {str(e)}")