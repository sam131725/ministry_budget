"""Accuracy test: 30 questions whose correct answers come straight from the database.

    python -m evals.run [number_of_questions]
"""
import json
import re
import sys
import time

from ministry_budget import agents, db, guardrails
from ministry_budget.config import MODEL, ROOT


def one(sql):
    return db.run_sql(sql)["rows"][0][0]


def cases():
    out = []
    for m in ["Defence", "Railways", "Home Affairs", "Education", "Health and Family Welfare",
              "Rural Development", "Agriculture and Farmers", "External Affairs", "Road Transport",
              "Communications"]:
        out.append((f"What is the total 2026-27 budget allocation for the Ministry of {m}?",
                    one(f"SELECT SUM(total_cr) FROM india_ministry_allocation WHERE ministry LIKE '%{m}%'")))
    for m in ["Defence", "Railways", "Education", "Road Transport"]:
        out.append((f"What is the capital allocation of the Ministry of {m} in 2026-27?",
                    one(f"SELECT SUM(capital_cr) FROM india_ministry_allocation WHERE ministry LIKE '%{m}%'")))
    for item in ["Total Expenditure", "Revenue Receipts", "Interest Payments", "Capital Receipts",
                 "Fiscal Deficit", "Revenue Deficit", "Primary Deficit", "Non Tax Revenue"]:
        for year, kind, label in [("2026-27", "budget_estimate", "budget estimate"),
                                  ("2024-25", "actual", "actual")]:
            out.append((f"What is India's {item.lower()} for {year} ({label}), in rupees crore?",
                        one(f"SELECT amount_cr FROM india_summary WHERE item LIKE '{item}%' "
                            f"AND fiscal_year='{year}' AND estimate_type='{kind}'")))
    return out      # 10 + 4 + 16 = 30


def correct(answer, expected):
    numbers = [float(n.replace(",", "")) for n in re.findall(r"\d[\d,]*(?:\.\d+)?", answer)]
    lakh = [float(n) * 100_000 for n in re.findall(r"(\d+\.\d+)\s*lakh", answer)]
    return any(abs(n - expected) <= 1 for n in numbers) or any(abs(n - expected) <= 5000 for n in lakh)


def main():
    selected = cases()[:int(sys.argv[1]) if len(sys.argv) > 1 else None]
    results = []
    for number, (question, expected) in enumerate(selected, 1):
        guardrails._recent.clear()
        started = time.monotonic()
        try:
            answer, _ = agents.answer(question)
            status = "correct" if correct(answer, expected) else "wrong"
        except Exception as error:           # quota or service failure, not a wrong answer
            answer, status = f"{type(error).__name__}: {error}"[:300], "error"
        seconds = round(time.monotonic() - started, 1)
        results.append({"question": question, "expected": expected, "status": status,
                        "seconds": seconds, "answer": answer})
        print(f"{number:2} {status:7} {seconds:5}s  {question}", flush=True)
        (ROOT / "data" / "eval_results.json").write_text(json.dumps(results, indent=1, ensure_ascii=False))
    count = {s: sum(r["status"] == s for r in results) for s in ("correct", "wrong", "error")}
    answered = count["correct"] + count["wrong"]
    print(f"\n{MODEL}: {count['correct']}/{answered} answered correctly, {count['error']} failed to run")


if __name__ == "__main__":
    main()
