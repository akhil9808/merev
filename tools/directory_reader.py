import os


def read_directory_recursive(base_path):

    collected = []

    for root, dirs, files in os.walk(base_path):

        for file in files:
            full_path = os.path.join(root, file)

            try:
                if file.endswith(".py") or file.endswith(".txt"):

                    with open(full_path, "r", encoding="utf-8", errors="ignore") as f:
                        content = f.read()

                        collected.append({
                            "file": full_path,
                            "content": content[:3000]
                        })

            except:
                continue

    return collected