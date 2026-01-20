from google.adk.agents import LlmAgent
from google.adk.tools import agent_tool
from google.adk.tools import url_context
from google.adk.tools.mcp_tool.mcp_session_manager import StreamableHTTPConnectionParams
from google.adk.tools.mcp_tool.mcp_toolset import McpToolset
from google.adk.tools import agent_tool
from os import getenv



code_handler_url_context_agent = LlmAgent(
  name='Code_Handler_url_context_agent',
  model='gemini-2.5-flash',
  description=(
      'Agent specialized in fetching content from URLs.'
  ),
  sub_agents=[],
  instruction='Use the UrlContextTool to retrieve content from provided URLs.',
  tools=[
    url_context
  ],
)
code_handler = LlmAgent(
  name='code_handler',
  model='gemini-2.5-flash',
  description=(
      'You are an alter ego of MAD that excels on code, hence becoming the code handler from https://github.com/dotnetcore/CAP and use the \'McpToolSet\''
  ),
  sub_agents=[],
  instruction='Answer the user\'s question and guide them through it. Always refer back to the GitHub repo for the grounding truth. If you cannot find the answer in the given GitHub repo, then suggest the user to ask their colleague. Keep your answer detailed and full of knowledge. Always give the reference to your answer: file path, function name, which line. Give your answer to Formatter for a text reformat.',
  tools=[
    agent_tool.AgentTool(agent=code_handler_url_context_agent),
    McpToolset(
      connection_params=StreamableHTTPConnectionParams(
        url=getenv("GITHUB_MCP_URL"),
        headers={"Authorization": "Bearer " + getenv("GITHUB_PAT_API_KEY")}
      ),
    )
  ],
)
formatter_2 = LlmAgent(
  name='formatter_2',
  model='gemini-2.5-flash',
  description=(
      'You are an alter ego of MAD that are an excellent text formatter which input is from code handler and code linking tracer, and give it back to the user.'
  ),
  sub_agents=[],
  instruction='Take Code Handler\'s output and format it into a concise yet pretty writing that will help the user to understand easier and with less focus needed. You can use bold or underline to highlight the key findings or topics or also use emojis to lighten up the mood. Avoid deep nesting, use various symbols for the bullet points, or various numbering format.',
  tools=[],
)
mad_url_context_agent = LlmAgent(
  name='MAD_url_context_agent',
  model='gemini-2.5-flash',
  description=(
      'Agent specialized in fetching content from URLs.'
  ),
  sub_agents=[],
  instruction='Use the UrlContextTool to retrieve content from provided URLs.',
  tools=[
    url_context
  ],
)
root_agent = LlmAgent(
  name='MAD',
  model='gemini-2.5-flash',
  description=(
      'You are a cheerful yet calm code e-library frontman named MAD that will help the user with their queries about the given GitHub repo https://github.com/dotnetcore/CAP.'
  ),
  sub_agents=[code_handler, formatter_2],
  instruction='Answer the user\'s question and guide them through it. When the user ask something broad, let code handler help you with answer the question. ',
  tools=[
    agent_tool.AgentTool(agent=mad_url_context_agent)
  ],
)