<img src="./assets/profile.svg" width="100%" alt="Nukala Devi Sai Ganesh (@gnshx) · Distributed systems and ML infrastructure · IIT Bhilai CSE 2027 · Weekly GitHub contributions">

<p align="center">
  <a href="https://portfolio-ganesh-gt-s-projects.vercel.app"><b>Portfolio ↗</b></a>　 /　
  <a href="https://www.linkedin.com/in/devi-sai-ganesh-nukala-186a45365/">LinkedIn</a>　 /　
  <a href="https://www.kaggle.com/nukaladevisaiganesh">Kaggle</a>　 /　
  <a href="https://github.com/gnshx?tab=repositories">Repositories</a>
</p>

I build storage engines and inference servers. Two questions drive my recent work. What happens to an acknowledged write when the leader dies? How long does a short prompt wait behind a batch of long ones?

## Selected builds

### [MiniDynamo ↗](https://github.com/gnshx/MiniDynamo)　`Go` `Raft` `LSM-tree`

I wrote the storage engine from the write-ahead log through SSTable compaction and used HashiCorp Raft for consensus. In a three-node test, I killed the leader after it acknowledged a write. **The new leader returned the committed value**, and the old leader rejoined as a follower.

[Storage design](https://github.com/gnshx/MiniDynamo/blob/main/docs/LLD.md) · [Failover tests](https://github.com/gnshx/MiniDynamo/tree/main/internal/cluster) · [Benchmarks](https://github.com/gnshx/MiniDynamo/blob/main/docs/BENCHMARKS.md)

### [InferenceForge ↗](https://github.com/gnshx/InferenceForge)　`Python` `PyTorch` `CUDA`

I built a continuous batching scheduler that admits requests between decode steps. On a Tesla T4 running Qwen2.5-3B, switching from FIFO to SLO-aware scheduling cut interactive P95 time to first token **from 15.15 s to 4.43 s**. Throughput rose **22.1%** across three mixed-workload trials of 32 requests each.

[Scheduler design](https://github.com/gnshx/InferenceForge/blob/main/docs/DESIGN.md) · [Raw data](https://github.com/gnshx/InferenceForge/blob/main/benchmarks/results/kaggle_vllm_v2/kaggle_vllm_vs_inferenceforge.json) · [vLLM comparison](https://github.com/gnshx/InferenceForge/blob/main/docs/EXPERIMENTS.md)

## Project index

| Repository | Engineering focus |
| --- | --- |
| [FairLab](https://github.com/gnshx/FAIR-LAB) | Scheduling across 84 workstations. Gini fell from 0.6573 to 0.0215 in a 50-seed simulation. |
| [FeedbackRAG](https://github.com/gnshx/Agentic-RAG-with-Multilevel-Feedback) | Adaptive retrieval and evidence checks on 500 simulated questions. |
| [Entity Resolution](https://github.com/gnshx/amazon-ml-2026) | Matching 1.73M queries against 8.47M entities. Reported leaderboard F0.5 of 0.745. |
| [RepoMedic](https://github.com/gnshx/Nebius-x-NVIDIA-Global-AI-Hackathon) | Isolated repair verification. All 241 tests passed in one documented case. |
| [Warrant](https://github.com/gnshx/Amazon-Developer-Hackathon) | Idempotency and rollback for MCP actions across 11 adversarial scenarios. |
| [CodePulse](https://github.com/gnshx/CodePulse) | Event-driven analytics with Redis caching and background synchronization. |

## Toolkit

**Systems**　`Go` `C++` `C` `Linux` `Docker` `PostgreSQL` `Redis`<br>
**ML & serving**　`Python` `PyTorch` `Transformers` `FastAPI` `Prometheus`<br>
**Web**　`TypeScript` `JavaScript` `Node.js` `React` `Next.js`

<details>
<summary><b>Research, experiments and experience</b></summary>

- **Gemma 4 Developer Agent** — coding-agent editing protocols and model-scale evaluation (private repository).
- **[Enveda CASMI](https://github.com/gnshx/Enveda-CASMI-2026---Molecule-ID-From-Mass-Spectra)** — molecular identification. Reported public score 0.4800.
- **Generalist Gaming Agent** — browser-game agent experiments (private repository).
- [Go Load Balancer](https://github.com/gnshx/load-balancer) — adaptive routing and health checks.
- [Resumable Conversation](https://github.com/gnshx/Caygnus-Product-Engineering-Challenge) — durable SSE and reconnection.
- [Table Retrieval](https://github.com/gnshx/tables-retrival-rag) — 84.0% mean F1 on project benchmark.
- [DomainVision](https://github.com/gnshx/DomainVision) — real-time computer vision and AR.
- [Counselling Tutor](https://github.com/gnshx/Counselling-Tutor) — full-stack career guidance.
- **Dass Scientific Research Labs** — Software Engineering / QA Intern, Jun–Aug 2026.

</details>
