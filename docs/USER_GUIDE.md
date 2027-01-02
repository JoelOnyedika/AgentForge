# AgentForge user guide

AgentForge lets you set up AI agents, give them instructions and documents, and use them from a web page or from your own code. You bring your own model provider key.

## Getting started

1. **Create an account** with your email and a password of at least 10 characters.
2. **Create an organization** under Workspace. Agents, keys and documents belong to it, and other organizations cannot see them.
3. **Save a provider key** under Workspace. Choose Groq, Grok (xAI), OpenAI or Claude and paste the key from that provider. Keys are encrypted and never shown again. Saving a new one replaces the old one.
4. **Create an agent** under New agent.

## Agents

An agent has a name, a model, instructions and, if you tick the box, two tools.

**Model** is written as `provider:model`, for example `groq:openai/gpt-oss-120b`. The provider part is `groq`, `xai`, `openai` or `anthropic`. Copy the model name exactly from the provider's own list.

**Instructions** tell the agent how to behave. Say what it is for, what tone to use, and what it should do when it does not know something.

**Tools** let the agent do arithmetic and read the current time (UTC).

The web page publishes an agent as soon as you create it. Under the **Agent** tab you can change it and publish a new version, read earlier versions, or archive it. An archived agent stops answering. Owners and admins can read the audit log under **Team**.

**No key yet?** Set the model to `mock:echo`. It repeats your message back, which is enough to try the screens.

## Chat

Replies appear as they are written, and **Stop** cancels one (agents with tools answer in one piece). Pick an agent and send a message (Enter sends, Shift+Enter adds a line). Reopen an earlier chat from **Past conversations**, or resend your last message with **Retry**. The agent remembers the last 10 exchanges of the conversation. **New conversation** starts fresh, as does switching agents or reloading the page.

Under the **Agent** tab you can load an earlier version into the form and publish it again. The **Activity** tab lists recent runs with their tool calls and timings. Archived agents can be restored from the list under your agents.

## Knowledge

Upload `.txt`, `.md` or `.pdf` files. PDFs can be about 4 MB, and scanned pages without real text cannot be read. For each question, AgentForge picks up to four passages that share words with it and gives them to the model.

- Each upload can be up to 200,000 characters. An agent holds up to 500 passages.
- Search matches words, not meaning. If an answer misses something, ask using the words in the document.
- Changes take effect immediately, without publishing.
- The passages are sent to your model provider along with your question.

## Tools from MCP servers

Owners and admins can connect an MCP server under **Tools & MCP**: enter its public `https` address and, if it needs one, a token. Press **Discover tools**, then tick the ones you trust. Ticked tools appear when you create a new agent. Unticking one stops every agent from using it. Only the Streamable HTTP transport is supported.

A tool can change things in the outside world, and anyone who can run the agent can cause it to be called, including people using an API key. There is no confirmation step, so approve with care.

### Servers to try

| Server | Address | Token |
|---|---|---|
| DeepWiki (questions about public GitHub projects) | `https://mcp.deepwiki.com/mcp` | none |
| Context7 (library documentation) | `https://mcp.context7.com/mcp` | your Context7 API key |
| GitHub | `https://api.githubcopilot.com/mcp/` | a GitHub token with only the access you need |
| Your own | run `python examples/mcp_server.py` | none, local development only |

## Using n8n

n8n is a tool for building automations by connecting boxes on a screen. It works with AgentForge both ways.

**Your agent uses n8n** (for example to send a WhatsApp message): in n8n, create a workflow with an **MCP Server Trigger**, attach the tools you want (such as the WhatsApp Business Cloud node), turn on Bearer auth and activate it. In AgentForge choose **n8n** under Tools & MCP, paste the Production URL and token, discover and approve the tools.

**n8n uses your agent**: add an **HTTP Request** node that sends `POST API_ADDRESS/api/v1/invoke`, with the header `Authorization: Bearer af_your_key` and the JSON body `{"message": "..."}`. The reply text is in `output`.

A hosted n8n cannot reach an API running on your own PC.

## Evaluations

Write up to eight tests, one per line:

    What is our refund window? | 14 days

Give the tests a name and press **Save test set** to reuse them. A test passes if the answer contains the text after the `|`, ignoring capitals. Running tests calls your provider once or more per line, so it can cost money.

## API keys

An API key lets another program use one agent. Only owners and admins can create or remove them. The key is shown once and can be set to expire after 7 or 90 days. The same tab shows the agent's usage for the last 30 days. Each key allows about 20 calls a minute.

    curl -X POST "API_ADDRESS/api/v1/invoke" \
      -H "Authorization: Bearer af_your_key" \
      -H "Content-Type: application/json" \
      -d '{"message": "Hello"}'

Include the `conversation_id` from the reply in your next request to continue the conversation.

## Teammates

An owner or admin creates an invitation under **Team** and sends the token to the person. They register with the invited email and paste the token under **Team**. Invitations last seven days.

| Role | Can do |
|---|---|
| Owner | Everything, including inviting admins |
| Admin | Agents, provider keys, API keys, invitations, audit log |
| Developer | Create, edit, publish and run agents; manage documents |
| Viewer | Read agents, run history and evaluation results |

## When something goes wrong

| Message | What to do |
|---|---|
| `provider returned HTTP 401` | The provider key is wrong. Save it again. |
| `provider returned HTTP 404` | Usually a misspelled model name. |
| `provider returned HTTP 429` | You have hit the provider's limit. Wait and retry. |
| `No ... API key saved` | Save a key for the provider named in the model. |
| `Saved key can no longer be read` | The server's encryption key changed. Save the provider key again. |
| `Too many attempts` | Wait 15 minutes before logging in again. |
| `Not signed in` | Sessions last 24 hours. Log in again. |

## MCP servers that need sign-in

Add the server without a token, press **Sign in with OAuth**, approve access on the provider's page, then discover its tools. This works with servers that allow apps to register themselves; others need a token. Everyone in the organization who can run the agent then acts through your account, so connect one with limited access.
