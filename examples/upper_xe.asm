. Read text from device F1, convert it to UPPERCASE,
. then write it to device 05 (SIC/XE)
UPPER   START   0
FIRST   STL     RETADR
        +JSUB   READ
        +JSUB   CONV
        +JSUB   WRITE
        J       @RETADR
.
. ---- read characters until 00 (end of input) ----
READ    CLEAR   X
        LDS     #100
RLOOP   TD      =X'F1'
        JEQ     RLOOP
        RD      =X'F1'
        COMP    #0
        JEQ     REND
        STCH    BUFFER,X
        TIXR    S
        JLT     RLOOP
REND    STX     LENGTH
        RSUB
.
. ---- convert a..z to A..Z ----
CONV    CLEAR   X
        LDT     LENGTH
CLOOP   COMPR   X,T
        JEQ     CEND
        CLEAR   A
        LDCH    BUFFER,X
        COMP    #97
        JLT     CNEXT
        COMP    #122
        JGT     CNEXT
        SUB     #32
        STCH    BUFFER,X
CNEXT   TIXR    T
        J       CLOOP
CEND    RSUB
.
. ---- write LENGTH characters to device 05 ----
WRITE   CLEAR   X
        LDT     LENGTH
WLOOP   COMPR   X,T
        JEQ     WEND
WWAIT   TD      =X'05'
        JEQ     WWAIT
        LDCH    BUFFER,X
        WD      =X'05'
        TIXR    T
        J       WLOOP
WEND    RSUB
.
RETADR  RESW    1
LENGTH  RESW    1
BUFFER  RESB    100
        END     FIRST
