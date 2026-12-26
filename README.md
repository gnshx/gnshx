<h1 align="center">Nukala Devi Sai Ganesh</h1>
<p align="center"><strong>Software Engineering · AI Systems · Distributed Infrastructure</strong><br>IIT Bhilai · Computer Science &amp; Engineering · Class of 2027</p>
<p align="center">
  <a href="https://portfolio-ganesh-gt-s-projects.vercel.app">Portfolio</a> ·
  <a href="https://www.linkedin.com/in/devi-sai-ganesh-nukala-186a45365/">LinkedIn</a> ·
  <a href="https://www.kaggle.com/nukaladevisaiganesh">Kaggle</a> ·
  <a href="https://github.com/gnshx?tab=repositories">Repositories</a>
</p>

I build distributed databases and inference systems. I test how they behave when a leader fails or when short prompts queue behind long generations.

## Featured projects

<a href="https://github.com/gnshx/MiniDynamo"><img src="./assets/MiniDynamo.svg" width="49%" alt="MiniDynamo in Go. Node 3 served the committed value after node 1 failed."></a>
<a href="https://github.com/gnshx/InferenceForge"><img src="./assets/InferenceForge.svg" width="49%" alt="InferenceForge in Python. Interactive P95 time to first token fell from 15.15 to 4.43 seconds on a Tesla T4."></a>

**[MiniDynamo](https://github.com/gnshx/MiniDynamo)** combines a custom LSM-tree storage engine with HashiCorp Raft. I tested leader loss, minority partitions, snapshot recovery and invalid writes across three replicas. [Cluster tests](https://github.com/gnshx/MiniDynamo/tree/main/internal/cluster) · [Benchmarks](https://github.com/gnshx/MiniDynamo/blob/main/docs/BENCHMARKS.md)

**[InferenceForge](https://github.com/gnshx/InferenceForge)** schedules LLM requests and manages per-sequence KV caches during continuous batching. With Qwen2.5-3B and a batch limit of four, SLO-aware scheduling improved throughput by **22.1%** over FIFO on a mixed workload. [Methodology and vLLM comparison](https://github.com/gnshx/InferenceForge/blob/main/docs/EXPERIMENTS.md)

## More engineering work

| Project | Engineering evidence |
| :--- | :--- |
| **[FairLab](https://github.com/gnshx/FAIR-LAB)** · Distributed systems | 84 workstations · transactional scheduling · Gini **0.6573 → 0.0215** (50-seed simulation) |
| **[FeedbackRAG](https://github.com/gnshx/Agentic-RAG-with-Multilevel-Feedback)** · AI systems | Adaptive retrieval, evidence verification, 500-question simulated benchmark |
| **[Entity Resolution](https://github.com/gnshx/amazon-ml-2026)** · ML | 1.73M queries / 8.47M reference entities · reported leaderboard F0.5 **0.745** |
| **[RepoMedic](https://github.com/gnshx/Nebius-x-NVIDIA-Global-AI-Hackathon)** · Coding agents | Isolated test verification · **241/241** tests passed in one documented repair case |
| **[Warrant](https://github.com/gnshx/Amazon-Developer-Hackathon)** · Reliable AI | MCP, idempotency, rollback · **11/11** adversarial scenarios in documented tests |
| **[CodePulse](https://github.com/gnshx/CodePulse)** · Full stack | Event-driven analytics, Redis caching and background synchronization |

<sub>Each project links to its evaluation context.</sub>

## Languages & tools

<p>
  <strong>Languages</strong><br>
  <img src="https://skillicons.dev/icons?i=cpp,c,python,go,ts,js&amp;perline=6" alt="C++, C, Python, Go, TypeScript, JavaScript" height="43">
</p>
<p>
  <strong>Backend, data & infrastructure</strong><br>
  <img src="https://skillicons.dev/icons?i=nodejs,express,fastapi,postgres,redis,mongodb,sqlite,docker,linux,git,githubactions&amp;perline=11" alt="Node.js, Express, FastAPI, PostgreSQL, Redis, MongoDB, SQLite, Docker, Linux, Git, GitHub Actions" height="43">
</p>
<p>
  <strong>AI, ML & product engineering</strong><br>
  <img src="https://skillicons.dev/icons?i=pytorch,sklearn,react,nextjs,tailwind,vercel&amp;perline=6" alt="PyTorch, scikit-learn, React, Next.js, Tailwind CSS, Vercel" height="43">
</p>

<sub>SQL · Hybrid retrieval · RAG · Agent evaluation · MCP · WebSockets · SSE · Concurrency · Observability</sub>

## Research & experiments

- **Gemma 4 Developer Agent** — coding-agent editing protocols and model-scale evaluation (private repository).
- **[Enveda CASMI](https://github.com/gnshx/Enveda-CASMI-2026---Molecule-ID-From-Mass-Spectra)** — molecular identification · reported public score 0.4800.
- **Generalist Gaming Agent** — browser-game agent experiments (private repository).

<details>
<summary><b>More projects and experience</b></summary>

- [Go Load Balancer](https://github.com/gnshx/load-balancer) — adaptive routing and health checks.
- [Resumable Conversation](https://github.com/gnshx/Caygnus-Product-Engineering-Challenge) — durable SSE and reconnection.
- [Table Retrieval](https://github.com/gnshx/tables-retrival-rag) — 84.0% mean F1 on project benchmark.
- [DomainVision](https://github.com/gnshx/DomainVision) — real-time computer vision and AR.
- [Counselling Tutor](https://github.com/gnshx/Counselling-Tutor) — full-stack career guidance.
- **Dass Scientific Research Labs** — Software Engineering / QA Intern, Jun–Aug 2026.

</details>
