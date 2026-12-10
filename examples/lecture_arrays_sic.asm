. Lecture 2: GAMMA[i] = ALPHA[i] + BETA[i], 100 words (SIC)
ARRADD  START   1000
        LDA     ZERO        initialize index value to 0
        STA     INDEX
ADDLP   LDX     INDEX       load index value to reg. X
        LDA     ALPHA,X     load word from ALPHA into reg. A
        ADD     BETA,X
        STA     GAMMA,X     store the result in a word in GAMMA
        LDA     INDEX
        ADD     THREE       add 3 to index value
        STA     INDEX
        COMP    K300        compare new index value to 300
        JLT     ADDLP       loop if less than 300
        RSUB
INDEX   RESW    1
ALPHA   RESW    100         array variables - 100 words each
BETA    RESW    100
GAMMA   RESW    100
ZERO    WORD    0           one-word constants
THREE   WORD    3
K300    WORD    300
        END     ARRADD
