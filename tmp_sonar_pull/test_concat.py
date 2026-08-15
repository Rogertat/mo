import ast

src = '''x = (
    UA
    "(KHTML, like Gecko)"
)
'''
try:
    ast.parse(src)
    print("parsed ok")
except SyntaxError as e:
    print("syntax error", e)
