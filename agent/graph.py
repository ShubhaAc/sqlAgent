from typing import Literal
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.checkpoint.memory import InMemorySaver


from agent.nodes import(
  list_tables,
  call_get_schema,
  get_schema_node,
  generate_query,
  run_query_node,
)

#Implement the agent with human-in-the-loop
def should_continue(state : MessagesState) -> Literal["__end__", "run_query"]:
  
  """
  Conditional edge - decides what happens after generate_query.
  If LLM made a tool call -> go to check query
  If LLM responded in plain text -> go to END
  """

  messages = state['messages']
  last_message = messages[-1]
  if not last_message.tool_calls:
    return END
  else:
    return "run_query"
  
def build_graph():

  """
  Assembles all nodes and edges into the final graph.
  Now included checkpointer to support pause and resume.
  """

  builder = StateGraph(MessagesState)

  #Add all nodes
  builder.add_node(list_tables)
  builder.add_node(call_get_schema)
  builder.add_node(get_schema_node,"get_schema")
  builder.add_node(generate_query)
  builder.add_node(run_query_node,"run_query")

  #Add edges(fixed order)
  builder.add_edge(START, "list_tables")
  builder.add_edge("list_tables", "call_get_schema")
  builder.add_edge("call_get_schema","get_schema")
  builder.add_edge("get_schema", "generate_query")

  #Conditional edge (branches are based on should_continue)- go to run_query or END
  builder.add_conditional_edges("generate_query",should_continue)

  # After running query go back to generate_query
  builder.add_edge("run_query","generate_query")

  #Checkpointer required for pause and resume
  checkpointer = InMemorySaver()
  agent = builder.compile(checkpointer = checkpointer)
  

  return agent





