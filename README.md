# Actions2Kook

A lightweight YouTube video notification bot powered by GitHub Actions and KOOK.

Automatically monitors YouTube channels via RSS feeds and sends new video notifications to KOOK.

## Features

- Monitor multiple YouTube channels.
- Send new video notifications.
- Automatically filter YouTube Shorts.

## Scheduling

GitHub Actions scheduled workflows can be unreliable due to execution delays and missed triggers.

To ensure more reliable execution, this project uses a free and open-source external [Cron Job](https://cron-job.org/en/) service to trigger GitHub Actions via `workflow_dispatch`.

## Configuration

1. Fork this repository.
2. Configure channels in `config/channels.json`.
3. Add the required GitHub Actions Secrets:
   - `KOOK_PIPE_TOKEN`
   - `KOOK_BOT_TOKEN`

## License

MIT
