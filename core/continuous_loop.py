import time
from core.learning_engine import LearningEngine


class ContinuousLoop:

    def __init__(self):
        self.learner = LearningEngine()

    def run(self, agent_loop, task_engine, tool_registry, query_optimizer):

        print("🚀 MEREV Learning Mode Started...\n")

        repo_list = [
            "karpathy/minGPT",
            "karpathy/nanoGPT",
            "Significant-Gravitas/AutoGPT",
            "yoheinakajima/babyagi",
        ]

        index = 0

        while True:
            try:
                print("\n🧠 Learning Cycle...\n")

                repo_name = repo_list[index % len(repo_list)]
                index += 1

                print(f"📖 Fetching: {repo_name}")

                learned = self.learner.learn_from_repo(repo_name)
                print("📚 Learned Knowledge:\n", learned)

                tools = self.learner.suggest_tools(learned)
                print("\n⚙️ Tool Ideas:\n", tools)

                repos = self.learner.suggest_repos(learned)
                print("\n🔗 Suggested Repos:\n", repos)

                time.sleep(15)

            except KeyboardInterrupt:
                print("\n🛑 Stopped.")
                break

            except Exception as e:
                print(f"❌ Error: {str(e)}")
                time.sleep(5)
