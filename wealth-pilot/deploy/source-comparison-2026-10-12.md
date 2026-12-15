# Server and repository source comparison — 2026-10-12

Compared `/home/ubuntu/cfagent` on `124.220.49.125` with local tracked files
and the freshly fetched Gitee `origin/main` at commit
`1d62a35373ed30e3b1e9c9dae6a1514eb0f17f5c`.

## Findings

- Local HEAD and Gitee main were identical before this comparison.
- 156 tracked files were byte-for-byte identical to the server.
- 17 source files differed only in credential configuration lines:
  `config.py`, `app/config.py`, 14 VSignals browser scripts, and the bundled
  TechMaster `llm_client.py`. The repository reads these values from environment
  variables; the server retains literal defaults. No business logic differences
  were found in these files.
- The server `.gitignore` lacks the repository's later exclusions for backups,
  authentication state and browser captures.
- Four files exist only in the repository: `.env.example`, `deploy/README.md`,
  `deploy/nginx/cfagent.conf`, and `deploy/systemd/cfagent.service`.
- Eight server-only browser capture/report files are already ignored by Git.
- The newest server application file modification dates were 2026-08-28 14:01,
  matching the deployed report freshness fix. The server directory has no Git
  history, so content comparison was used instead of timestamps alone.

## Result

The server has no newer application implementation to import. Local and Gitee
already contain the latest deployed business logic, including K-line rendering
and report snapshot freshness fixes. The repository is more complete for source
control and deployment documentation; its environment-based configuration and
ignore rules were retained.

The comparison excluded virtual environments, Node dependencies, databases,
authentication state, environment files, logs and deployment backups. No running
server files or service state were changed by this synchronization.
