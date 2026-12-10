. Lecture 3, example 1: RESULT = NUM1 + NUM2
FIRST   START   1000
        LDA     NUM1
        ADD     NUM2
        STA     RESULT
NUM1    WORD    5
NUM2    WORD    10
RESULT  RESW    1
        END     FIRST
