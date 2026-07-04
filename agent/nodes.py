from typing import Literal
from langchain.messages import AIMessage
from langgraph.graph import  MessagesState
from langgraph.prebuilt import ToolNode
from agent.tools import tools, tool
from agent.model import model
from langgraph.types import interrupt
from langchain_core.runnables import RunnableConfig


#Define application steps

#tool nodes to wrap tools so the graph can execute them
get_schema_tool = next(tool for tool in tools if tool.name =='sql_db_schema')
get_schema_node = ToolNode([get_schema_tool],name = 'get_schema')

run_query_tool = next(tool for tool in tools if tool.name == "sql_db_query")

# Wrap sql_db_query with a human interrupt step before execution
@tool(
    run_query_tool.name,
    description = run_query_tool.description,
    args_schema = run_query_tool.args_schema,
)

def run_query_tool_with_interrupt(config:RunnableConfig, **tool_input):
    
    """
    Pauses graph and waits for human to accept, edit, or give feedback on the SQL query.
    """
    
    request  = {
      "action":run_query_tool.name,
      "args": tool_input,
      "description": "Please review the SQL query before execution",
    }

    #Graph pauses here and waits for human input

    response = interrupt([request])

    # If Human said ok - run query 
    if response["type"] == "accept":
      tool_response = run_query_tool.invoke(tool_input, config)
    
    #If human edited the query - run their version

    elif response['type'] == "edit":
      tool_input = response["args"]["args"]
      tool_response = run_query_tool.invoke(tool_input, config)
    
    # Human gave feedback - send it back to LLM instead of running

    elif response["type"] == "response":
      tool_response =f"User feedback: {response['args']}"
    
    else:
      raise ValueError(f"Unsupported response type: {response['type']}")
    
    return tool_response

# Use interrupt version instead of original run_query_tool
run_query_node = ToolNode([run_query_tool_with_interrupt], name = 'run_query')



def list_tables(state : MessagesState):

  """
  First node to run. Forces a call to sql_db_list_tables without asking the LLM - we always want this to run first.
  """

  tool_call = {
    "name": "sql_db_list_tables",
    "args":{},
    "id":"abc123",
    "type":"tool_call"
  }

  tool_call_message = AIMessage(content = "", tool_calls = [tool_call])
  list_tables_tool = next(tool for tool in tools if tool.name == "sql_db_list_tables")
  tool_message = list_tables_tool.invoke(tool_call)
  response = AIMessage(f"Available tables: {tool_message.content}")

  return {"messages": [tool_call_message, tool_message, response]}

def call_get_schema(state:MessagesState):

  """
  Forces the LLM to call sql_db_schema.
  LLM decides which tables to get schema for based on the question.
  """
  system_message = {
        "role": "system",
        "content": "You must call the sql_db_schema tool with ALL tables that might be needed to answer the user's question. Include related tables too. Pass them as a comma-separated string. Only call the tool, do not respond with text."
    }
  
  llm_with_tools = model.bind_tools([get_schema_tool], tool_choice = "any")
  response = llm_with_tools.invoke([system_message]+state['messages'])
  return {'messages':[response]}

#system prompt for generate query node

generate_query_system_prompt = """
You are an agent designed to interact with a SQL database.
Given an input question, create a syntatically correct {dialect} query to run,
then look at the results of the query and return the answer. Unless the user 
specifies a specific number of examples they wish to obtain, always limit your 
query to at most {top_k} results.

You can order the results by a relevant column to return the most interesting
examples in the database. Never query for all the columns from a specific table, 
only ask for relevant columns from the given table.

DO NOT make any DML statements (INSERT, UPDATE, DELETE, DROP, etc.) to the database.
""".format(dialect = "sqlite", top_k = 5)

def generate_query(state : MessagesState):

  """
  LLM reads the conversation so far (tables + schema ) and 
  generates a SQL query to answer the user's question.
  """

  system_message = {
    "role":"system",
    "content" : generate_query_system_prompt,
  }
  llm_with_tools = model.bind_tools([run_query_tool])
  response = llm_with_tools.invoke([system_message] + state["messages"])
  
  return {"messages":[response]}

# system query for check_query node
check_query_system_prompt = """

You are a SQL expert with a strong attention to detail.
Double check the {dialect} query for common mistakes, including:
- Using NOT IN with NULL values
- Using UNION WHEN UNION ALL should have been used
- Using BETWEEN for exclusive ranges
- Data type mismatch in predicates
- Properly quoting identifiers
- Using the correct number of arguments for functions
- Casting to the correct data type
- Using the proper columns for joins

If there are any of the above mistakes, rewrite the query. If there are no mistakes, just reproduce the original query.

You will call the appropriate tool to execute the query after running this check.

""".format(dialect = "sqlite")

def check_query(state: MessagesState):

  """
  LLM double checks the generated SQL query for mistakes before it gets executed.
  """
  system_message = {

    "role": "system",
    "content" :check_query_system_prompt + "\nYou must call the sql_db_query tool with the corrected or original query. Only call the tool, donot respond with text."

  }
  tool_call = state["messages"][-1].tool_calls[0]
  user_message = {"role":"user", "content": tool_call["args"]["query"]}
  llm_with_tools = model.bind_tools([run_query_tool], tool_choice = "any")
  response = llm_with_tools.invoke([system_message, user_message])
  response.id = state['messages'][-1].id

  return {"messages":[response]}

