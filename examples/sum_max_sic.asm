. Find the SUM and the MAXIMUM of 5 numbers (SIC)
MAXSUM  START   1000
FIRST   LDA     ZERO
        STA     SUM
        STA     INDEX
        LDA     ARR
        STA     MAX
LOOP    LDX     INDEX
        LDA     SUM
        ADD     ARR,X
        STA     SUM
        LDA     ARR,X
        COMP    MAX
        JGT     NEWMAX
        J       NEXT
NEWMAX  STA     MAX
NEXT    LDA     INDEX
        ADD     THREE
        STA     INDEX
        COMP    K15
        JLT     LOOP
        RSUB
ARR     WORD    12
        WORD    45
        WORD    7
        WORD    30
        WORD    21
SUM     RESW    1
MAX     RESW    1
INDEX   RESW    1
ZERO    WORD    0
THREE   WORD    3
K15     WORD    15
        END     FIRST
