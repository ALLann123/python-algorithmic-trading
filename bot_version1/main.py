
import asyncio

from datetime import datetime
from zoneinfo import ZoneInfo

from agent.graph import run_agent


async def main():

    print("=" * 65)
    print("       S&P 500 FOREX NEWS INTELLIGENCE AGENT")
    print("=" * 65)

    now = datetime.now(
        ZoneInfo("America/New_York")
    )

    print(f"\nNew York time: {now:%Y-%m-%d %H:%M:%S}")

    print("\nAvailable commands:")
    print("1. market  - Today's market briefing")
    print("2. events  - Upcoming economic events")
    print("3. fed     - Federal Reserve news")
    print("4. yields  - Treasury yield analysis")
    print("5. custom  - Ask your own question")
    print("6. exit    - Close application")

    while True:

        command = input("\nSelect command: ").strip().lower()

        if command == "exit":
            break

        questions = {

            "market": """
            Prepare a comprehensive S&P 500 market briefing.

            Retrieve the Forex Factory calendar,
            Federal Reserve news and Treasury yields.

            Focus on upcoming high-impact USD events
            and their potential influence on US equities.
            """,

            "events": """
            Retrieve upcoming high-impact USD economic events.

            Focus on CPI, PCE, NFP, FOMC, GDP,
            unemployment and retail sales.

            Explain why each event matters to the S&P 500.
            """,

            "fed": """
            Retrieve recent Federal Reserve announcements,
            monetary policy updates and speeches.

            Explain their possible implications for
            S&P 500 market expectations.
            """,

            "yields": """
            Retrieve the latest available 2-year and
            10-year US Treasury yields.

            Explain their potential implications for
            equity valuations and S&P 500 sentiment.
            """
        }

        if command == "custom":

            question = input(
                "\nAsk your question: "
            ).strip()

            if not question:
                continue

        elif command in questions:

            question = questions[command]

        else:

            print("Invalid command.")
            continue

        print("\nAnalyzing market information...")
        print("-" * 65)

        try:

            report = await run_agent(question)

            if isinstance(report, str):
                print(report)
            else:
                print(report)

        except Exception as exc:

            print(f"\nAgent error: {exc}")

        print("\n" + "=" * 65)


if __name__ == "__main__":

    asyncio.run(main())
