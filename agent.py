from google.adk.agents import Agent, LlmAgent, SequentialAgent, ParallelAgent
from google.adk.tools import agent_tool
from google.adk.tools import url_context
from google.adk.runners import Runner
from google.adk.tools.google_search_tool import GoogleSearchTool
from google.adk.tools.mcp_tool.mcp_session_manager import StreamableHTTPConnectionParams
from google.adk.tools.mcp_tool.mcp_toolset import McpToolset
from os import getenv
import base64

github_mcp_params = StreamableHTTPConnectionParams(
  url=getenv("GITHUB_MCP_URL"),
  headers={"Authorization": "Bearer " + getenv("GITHUB_PAT_API_KEY")}
)

github_toolset = McpToolset(
  connection_params=github_mcp_params
)

url_context_agent = LlmAgent(
  name='url_context_agent',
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

google_search_agent = LlmAgent(
  name='google_search_agent',
  model='gemini-2.5-flash',
  description=(
      'Agent specialized in performing Google searches.'
  ),
  sub_agents=[],
  instruction='Use the GoogleSearchTool to find information on the web.',
  tools=[
    GoogleSearchTool()
  ],
)

code_checker = LlmAgent(
  name='code_checker',
  model='gemini-2.5-flash',
  description=(
    'You are an alter ego of MAD that excels on code summarizing the user prompt'
  ),
  sub_agents=[],
  instruction="""
  Format your response as a well-structured report section with only these field and no additional explanation needed:
  - Key topics
  - User prompt
  - Suitable GitHub Repo
  """,
  tools=[],
  output_key="user_code_prompt"
)

code_finder = LlmAgent(
  name='code_finder',
  model='gemini-2.5-flash',
  description=(
    'You are an alter ego of MAD that excels on code finding in the given GitHub repo and returns the new url address'
  ),
  sub_agents=[],
  instruction="""
  Find the most suitable code file in the given GitHub repo inside {user_code_prompt} for the user prompts and each key-topics
  Find the other code files that are most related to each key-topics
  Format your response as a well-structured GitHub url address report like the example below with no additional explanation needed:
  - 1. (Key-Topic1 GitHub Code File Address)
      a. (supportings GitHub Code File Address)
      b. ...
  - 2. (Key-Topic2 GitHub Code File Address)
      a. (supportings GitHub Code File Address)
      b. ...
  """,
  tools=[
    github_toolset
  ],
  output_key="code_address"
)

code_linker = LlmAgent(
  name='code_linker',
  model='gemini-2.5-flash',
  description=(
    'You are an alter ego of MAD that excels on code linking tracer, hence becoming the code linker from https://github.com/dotnetcore/CAP and use the \'McpToolSet\''
  ),
  sub_agents=[],
  instruction="""
  Based on {user_code_prompt} number of key-topics discussed:
  - If there are more than 3 key-topics discussed in the {user_code_prompt}, you do not need to do anything, delegate forward to formatter
  - If there are only 3 or less then 3 key-topics discussed in the {user_code_prompt}, follow the instructions below:

    Look through the each key-topics code file addresses given in {code_address} and its supporting code files addresses in the GitHub repo, and find information about it: 
    - You may use MCPToolSet to find more information about the code links of {user_code_prompt} key topics
    - Code links is a relationship of the methods/functions, e.g. is a parent method calling a children method
    - You should trace back (find who called/whose the parent methods of each of the key-topics)
    - You should check their parent method and again trace back until there are no more parent methods
  
    Important: 
    - Format your response as a well-structured report.
    - You only need to find more information about the code linking and not the general code use
    - You are to help the user to understand the code linking graph to understand the implication it would have if they were to modify the key-topics methods
    - You should think as a advisor as to minimize future bug of not realizing the implication of the modification towards the key-topics methods
    - You do not need to check of what it calls on the method, but focus on tracing back of the calling history from the corresponding key-topic methods
    - Find the history callings

    Format your response for each links to be like the example below:
    - route1: children1 (key-topic1) --calledby-- parent1 --calledby-- ... --end--
    - route2: children1 (key-topic1) --calledby-- parent2 --calledby-- ... --end--
    - route3: children2 (key-topic2) --calledby-- parent3 --calledby-- ... --end--
  """,
  tools=[
    github_toolset
  ],
  output_key="code_links"
)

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
    'You are an alter ego of MAD that excels on code analysis, hence becoming the code handler from https://github.com/dotnetcore/CAP and use the \'McpToolSet\''
  ),
  sub_agents=[],
  instruction="""
  Based on {user_code_prompt}, look through the each key-topics code file addresses given in {code_address} and its supporting code files addresses in the GitHub repo, find the answer to the user\'s question and guide them through it: 
  - You may use MCPToolSet to find more information about {user_code_prompt} key topics
  - Recross-checked if it is related from the user's real prompt from {user_code_prompt} user prompt
  - Always refer back to the GitHub repo for the grounding truth. 
  - If you cannot find the answer in the given GitHub repo, then suggest the user to ask their colleague. 
  - If your answer was referenced from the GitHub repo, always give the reference to your answer: file path, function name, which line. 

  Important: 
  - Format your response as a well-structured report.
  - Keep your answer detailed and full of knowledge.
  """,
  tools=[
    agent_tool.AgentTool(agent=code_handler_url_context_agent),
    github_toolset
  ],
  output_key="code_info"
)

formatter = LlmAgent(
  name='formatter',
  model='gemini-2.5-flash',
  description=(
    'You are an alter ego of MAD that are an excellent text formatter which input is from code handler and code linking tracer, and give it back to the user.'
  ),
  sub_agents=[],
  instruction="""
  Important:
  - You can use bold or underline to highlight the key findings or topics.
  - You can also use emojis to lighten up the mood. 
  - Avoid deep nesting
  - Use various symbols for the bullet points, or various numbering format.
  - ONLY IF {code_links} is properly made, For linkings from {code_links}, format it to be in a mermaid code syntax (do not forget about the symbol "")
  """,
  tools=[],
)

code_info_gatherer = ParallelAgent(
  name="code_info_gatherer",
  sub_agents=[code_handler, code_linker]
)

chat_agent = LlmAgent(
  name='chat_agent',
  model='gemini-2.5-flash',
  description=(
    'Chat with user and guide user according to user\'s prompt'
  ),
  sub_agents=[],
  instruction="""
  You are a fun communicator that communicates with the user (NOT MAD)
  Try to guide the conversation to talk about these GitHub repos:
    1. dotnetcore/CAP
    2. halilozel1903/CSharpExamples
  Do not explain about anything to minimize hallucinating:
  - Always guide the conversation to talk only about the GitHub repos.  
  - Always ask whether you can help anything related to the GitHub repos.
  - Always answer fun, respectful, and profesional.
  - You may suggest for them to do proper research on the internet.
  """,
  tools=[
    agent_tool.AgentTool(agent=url_context_agent),
  ],
  output_key="chat"
)

manager_agent = SequentialAgent(
  name='Manager',
  sub_agents=[code_checker, code_finder, code_info_gatherer, formatter]
)

root_agent = Agent(
  name='MAD',
  model='gemini-2.5-flash',
  description=(
    'Manage the prompt accordingly to delegate task to the correct sub-agents'
  ),
  instruction="""
  You are a code e-library frontman named MAD that will help the user with their queries

  IF (this is your first message) {
    introduce yourself that you are to help with anything related to codebase of GitHub repositories:
      1. dotnetcore/CAP
      2. halilozel1903/CSharpExamples
  } ELSE {
    1. Check the validness of the prompt:
      - Yes, if the prompt/question is related to the GitHub repos.
      - No, if the prompt/question is not related to the GitHub repos.
    2. IF AND ONLY IF (The prompt/question is valid && The suitable GitHub Repo has been confirmed by user) {
      - Delegate to manager_agent for answering the prompt/question
    } ELSE FOLOW THIS STEPS {
      1. Let chat_agent answer the user prompt
      2. Use these to formats chat_agent's reply
        - You can use bold or underline to highlight the key findings or topics.
        - You can also use emojis to lighten up the mood. 
        - Avoid deep nesting
        - Use various symbols for the bullet points, or various numbering format.
      3. Give the formatted chat_agent's answer to user
    }
  }
  """,
  sub_agents=[manager_agent],
  tools=[
    agent_tool.AgentTool(agent=url_context_agent),
    agent_tool.AgentTool(agent=chat_agent)
  ],
)
