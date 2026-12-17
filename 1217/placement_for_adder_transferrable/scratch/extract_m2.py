s = open('scratch/c14.py', encoding='utf-8-sig').read()
k = "M2_SCRIPT_CODE = '''"
i = s.index(k) + len(k)
j = s.index("'''", i)
code = s[i:j]
open('scratch/m2_from_c14.py', 'w', encoding='utf-8').write(code)
print(len(code.encode()))
print(s[j:j+1200])
