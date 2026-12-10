. Lecture 6: GAMMA[i] = ALPHA[i] + BETA[i], 100 words (SIC/XE)
ARRADD  START   0
        LDS     #3
        LDT     #300
        LDX     #0
ADDLP   LDA     ALPHA,X     load from ALPHA to reg A
        ADD     BETA,X
        STA     GAMMA,X     store in a word in GAMMA
        ADDR    S,X         add 3 to index value
        COMPR   X,T         compare to 300
        JLT     ADDLP       loop if less than 300
        RSUB
ALPHA   RESW    100
BETA    RESW    100
GAMMA   RESW    100
        END     ARRADD
