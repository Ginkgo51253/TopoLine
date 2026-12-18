-- Dedicated, empty GUI process only.
(
    local root = (dotNetClass "System.Environment").GetEnvironmentVariable "TOPOLINE_RUN"
    if root != undefined and objects.count == 0 and maxFileName == "" do (
        global topoTestDir = root
        local report = createFile (root+"\\build\\max.txt")
        format "Startup\n" to:report
        close report
        python.execute "from pymxs import runtime as rt; import os,traceback; p=os.path.join(rt.topoTestDir,'tests','workflow.py'); f=open(os.path.join(rt.topoTestDir,'build','max.txt'),'a')"
        python.execute "try:\n eval(compile(open(p,'rb').read(),'<test>','exec'),dict(__file__=p))\nexcept Exception:\n f.write(repr(traceback.format_exc()))\nfinally:\n f.close()"
    )
)
