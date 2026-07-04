import json 
from agent.graph import build_graph
import pathlib
from langgraph.types import Command

#Build the agent
agent = build_graph()

#Save graph visualization to a file
pathlib.Path("graph.png").write_bytes(agent.get_graph().draw_mermaid_png())
print("Graph saved to graph.png")
print("\nType 'exit' to quit\n")

# Config required for checkpointer to save and resume state
# thread_id identifies this conversation session
config = {"configurable":{
  "thread_id":1
}}

#Invoke the agent 

# Keep asking questions until user types 'exit'
while True:
  question = input("\nAsk a question about the database:")

  if question.lower() == "exit":
    print('Bye!!!!')
    break

  print(f"\nQuestion:{question}\n")
  print("-"*50)

  #Stream the agent until it hits interrupt or finishes
  for step in agent.stream(
    {
      "messages":[{
        "role":"user",
        "content":question
      }]
    },
    config,
    stream_mode = "values",
  ):
    step['messages'][-1].pretty_print()
    
  #Check if agent is paused at an interrupt
  state = agent.get_state(config)

  if state.next:
    #Show the SQL query that needs review
    interrupt_data = state.tasks[0].interrupts[0].value[0]

    print("\n" + "=" * 50)
    print("AGENT PAUSED - Review this SQL query:")
    print(f"\n{interrupt_data['args']['query']}\n")
    print("Options: 'accept' / 'edit' / 'response'")
    print("=" * 50)

    user_choice = input("\nYour choice:").strip().lower()

    if user_choice == "accept":
        # Run query as it is
        resume_command = Command(resume = {"type":"accept"})

    elif user_choice == "edit":
      #User provided corrected query
      new_query = input("Enter your corrected query: ").strip()
      resume_command = Command(resume = {
        "type":"edit",
        "args":{
          "args":{
            "query": new_query
          }
        }
      })
    
    elif user_choice == "response":
      #User gives feedback which is sent to LLM
      feedback = input("Enter your feedback: ").strip()
      resume_command = Command(resume = {
        "type":"response",
        "args":feedback
      })

    else:
          print("Invalid choice, accept by default.")
          resume_command = Command(resume={"type": "accept"})

    # Resume the agent with user's decision
    print("\n" + '-' * 50)
    for step in agent.stream(resume_command, config, stream_mode="values"):
        step["messages"][-1].pretty_print()

    # Keep handling interrupts until agent fully finishes
    while True:
        state = agent.get_state(config)
        if not state.next:
            break

        # Agent paused again - show new query for review
        interrupt_data = state.tasks[0].interrupts[0].value[0]
        print("\n" + "=" * 50)
        print("AGENT PAUSED - Review this SQL query:")
        print(f"\n{interrupt_data['args']['query']}\n")
        print("Options: 'accept' / 'edit' / 'response'")
        print("=" * 50)

        user_choice = input("\nYour choice:").strip().lower()

        if user_choice == "accept":
            resume_command = Command(resume={"type": "accept"})
        elif user_choice == "edit":
            new_query = input("Enter your corrected query: ").strip()
            resume_command = Command(resume={"type": "edit", "args": {"args": {"query": new_query}}})
        elif user_choice == "response":
            feedback = input("Enter your feedback: ").strip()
            resume_command = Command(resume={"type": "response", "args": feedback})
        else:
            print("Invalid choice, accepting by default.")
            resume_command = Command(resume={"type": "accept"})

        for step in agent.stream(resume_command, config, stream_mode="values"):
            step["messages"][-1].pretty_print()