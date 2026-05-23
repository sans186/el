from LLM_CLASS import glm


def get_image_conclusion(llm,image_path):
    response = llm.image_resp(image_path)
    return response.choices[0].message.content

def chat(llm):
    while True:
        user = input().strip()
        if user == "exit" or user is None:
            break
        llm.chat.append({"role": "user", "content": user})
        response = llm.func_call_resp()
        reply = response.choices[0].message
        if reply.tool_calls:
            for tool_call in reply.tool_calls:
                fn_name = tool_call.function.name
                fn_to_call = llm.available_functions.get(fn_name)
                if fn_to_call:
                    try:
                        res = fn_to_call()
                        res_str = "无返回值" if res is None else str(res)
                    except Exception as e:
                        print(e)
                        res_str = f"执行错误:{str(e)}"
                    llm.chat.append({
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": res_str
                    })
            second_response = llm.resp()
            second_reply = second_response.choices[0].message.content
            print(second_reply)
            llm.chat.append({"role": "assistant", "content": second_reply})
        else:
            print(reply.content)
def main():
    llm=glm
    print(get_image_conclusion(llm,r"C:\Users\29488\Desktop\1764901804.jpg"))

def call():
    main()
if __name__=="__main__":
    main()