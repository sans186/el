from pathlib import Path
import json

from click import open_file

def func_log(f):
    def wrapper(*args, **kwargs):
        print(f"调用了 {f.__name__} 函数,参数: {kwargs}")
        return f(*args, **kwargs)
    return wrapper

class FileTool:
    @staticmethod
    def read_json(file,key):
        with open(file,"r",encoding="utf-8") as f:
            data=json.load(f)
            return data[key]

    @staticmethod
    def write_json(file,key,value):
        with open(file,"r",encoding="utf-8") as f:
            data=json.load(f)
        data[key]=value
        with open(file,"w",encoding="utf-8") as f:
            json.dump(data,f,ensure_ascii=False,indent=2)

    @staticmethod
    def read_txt(file):
        with open(file,"r",encoding="utf-8") as f:
            return f.read()
    @staticmethod
    def write_txt(file,text="",append=False):
        with open(file,"a" if append else "w",encoding="utf-8") as f:
            f.write(text)

