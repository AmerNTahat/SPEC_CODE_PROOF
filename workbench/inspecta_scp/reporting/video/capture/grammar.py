"""Create a temporary TextMate grammar for SysML with embedded GUMBO."""
import json

def install(tmp, settings):
    """Write the extension into a new private profile and adjust its colors."""
    target=tmp/'isolated/extensions/scp.sysml-gumbo-1.0.0'
    target.mkdir(parents=True)
    manifest={'name':'sysml-gumbo','displayName':'SCP SysML and GUMBO','publisher':'scp','version':'1.0.0','engines':{'vscode':'^1.70.0'},'capabilities':{'untrustedWorkspaces':{'supported':True}},'contributes':{'languages':[{'id':'scpsysml','extensions':['.sysml','.sysmlv2'],'aliases':['SysML and GUMBO']}],'grammars':[{'language':'scpsysml','scopeName':'source.scpsysml','path':'./sysml.tmLanguage.json'}]}}
    (target/'package.json').write_text(json.dumps(manifest))
    rules=[
        ('comment.line.double-slash',r'//.*$'),
        ('string.quoted.double',r'"[^"]*"'),
        ('keyword.control',r'\b(?:guarantee|assume|integration|compute|initialize|invariant|pre|post|case|if|then|else|return|requires|ensures|language|port|part|def|private|public|import|alias|in|out|inout|package|enum|attribute|connection|connect|to|flow|action|item|state|constraint|doc|ref|allocation|use|is|allocate|for|end)\b'),
        ('constant.numeric',r'\b(?:[0-9]+|true|false|s32|u32|s64)\b'),
        ('keyword.operator',r'\b(?:and|or|not|implies)\b|[><=:!&|?]+'),
        ('entity.name.function',r'\b[a-zA-Z_]\w*(?=\s*\()'),
        ('entity.name.type',r'\b[A-Z]\w*\b')]
    patterns=[{'name':f'{scope}.scpsysml','match':expr} for scope,expr in rules]
    grammar={'scopeName':'source.scpsysml','patterns':[{'begin':r'/\*\s*\{','end':r'\}\s*\*/','patterns':patterns},{'name':'comment.block.scpsysml','begin':r'/\*','end':r'\*/'}]+patterns}
    (target/'sysml.tmLanguage.json').write_text(json.dumps(grammar))
    settings['files.associations']={'*.sysml':'scpsysml','*.sysmlv2':'scpsysml','*.rs':'rust'}
    settings['editor.tokenColorCustomizations']={'comments':'#376033','keywords':'#5621A3','strings':'#8C2E15','numbers':'#005C73','functions':'#703800','types':'#004694','textMateRules':[{'scope':'keyword.operator.scpsysml','settings':{'foreground':'#97204B'}}]}
    return target.parent
