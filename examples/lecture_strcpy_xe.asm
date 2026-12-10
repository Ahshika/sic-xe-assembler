. Lecture 6: copy one string to another (SIC/XE)
STRCPY  START   0
        LDT     #11         initialize register T to 11
        LDX     #0          initialize index register to 0
MOVECH  LDCH    STR1,X      load char from STR1 to reg A
        STCH    STR2,X      store char into STR2
        TIXR    T           add 1 to the index, compare to 11
        JLT     MOVECH      loop if "less than" 11
        RSUB
STR1    BYTE    C'TEST STRING'
STR2    RESB    11
        END     STRCPY
