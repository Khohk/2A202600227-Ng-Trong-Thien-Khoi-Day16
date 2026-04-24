# Lab 16 Benchmark Report

## Metadata
- Dataset: hotpot_100.json
- Mode: cerebras
- Records: 120
- Agents: react, reflexion

## Summary
| Metric | ReAct | Reflexion | Delta |
|---|---:|---:|---:|
| EM | 0.8167 | 0.9333 | 0.1166 |
| Avg attempts | 1 | 1.3 | 0.3 |
| Avg token estimate | 952.63 | 1658.13 | 705.5 |
| Avg latency (ms) | 3430.18 | 5791.43 | 2361.25 |

## Failure modes
```json
{
  "react": {
    "none": 49,
    "wrong_final_answer": 11
  },
  "reflexion": {
    "none": 56,
    "wrong_final_answer": 4
  },
  "overall": {
    "none": 105,
    "wrong_final_answer": 15
  }
}
```

## Extensions implemented
- structured_evaluator
- reflection_memory
- benchmark_report_json
- mock_mode_for_autograding

## Discussion
Reflexion helps when the first attempt stops after the first hop or drifts to a wrong second-hop entity. The tradeoff is higher attempts, token cost, and latency. In a real report, students should explain when the reflection memory was useful, which failure modes remained, and whether evaluator quality limited gains.
