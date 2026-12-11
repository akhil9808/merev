def run_diagnostics(agent, tools):

    tests = [
        ("learn", "learn from https://github.com/karpathy/minGPT"),
        ("memory", "what you learned"),
        ("think", "what can be built using your knowledge"),
        ("tool", "use tool weather delhi")
    ]

    for name, t in tests:
        print("\n====================")
        print("TEST:", name)

        out = agent.run(t, tools, None)

        print("OUTPUT:", out[:300])

        if len(out) < 20:
            print("❌ WEAK OUTPUT")
        else:
            print("✅ OK")