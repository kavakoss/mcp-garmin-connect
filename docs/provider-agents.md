# Provider demo agents

`garmin-mcp ask` answers one question from the terminal. It sends your question to an LLM provider, lets the model call the Garmin tools, and prints the answer. It is a small demo for when you have no MCP client. For daily use, connect a [client](clients/README.md) instead.

This command sends the Garmin data that the model asks for to the provider you choose. It refuses to run unless you add `--allow-external-health-data`.

## Set up

Configure Garmin first, as for the server ([Configuration](configuration.md)). Then set the key of one provider:

| Provider | `--provider` | Key | Default model | API |
|---|---|---|---|---|
| DeepSeek | `deepseek` (default) | `DEEPSEEK_API_KEY` | `deepseek-v4-pro` | OpenAI-compatible Chat Completions |
| OpenAI | `openai` | `OPENAI_API_KEY` | `gpt-5` | OpenAI Chat Completions |
| Claude | `claude` | `ANTHROPIC_API_KEY` | `claude-sonnet-5` | Anthropic Messages |
| OpenRouter | `openrouter` | `OPENROUTER_API_KEY` | `google/gemini-3-flash-preview` | OpenAI-compatible Chat Completions |
| Gemini | `gemini` | `GEMINI_API_KEY` | `gemini-3.6-flash` | Gemini Generate Content |

API access can need a paid account or credits, even if the provider's web app has a free tier. Model and base URL can be changed with [environment variables](configuration.md#provider-demo-agents).

## Ask

From a source checkout:

```bash
uv run garmin-mcp ask "How is my recovery today?" --provider deepseek --allow-external-health-data
uv run garmin-mcp ask "Summarize my running for 90 days." --provider openai --allow-external-health-data
uv run garmin-mcp ask "What should I focus on this week?" --provider claude --allow-external-health-data
```

With the published package, replace `uv run garmin-mcp` with `uvx mcp-garmin-connect`.

| Option | Default | Purpose |
|---|---|---|
| `--provider` | `deepseek` | One of the five providers above |
| `--model` | the provider's default | Another model of that provider |
| `--max-tool-rounds` | `4` | How many times the model may call tools before it must answer |
| `--allow-external-health-data` | off | Required. Confirms that Garmin data may go to the provider |

To try it with fictional data, set `GARMIN_DEMO=1`. The question and the sample data still go to the provider, so the option and a provider key are still needed.
