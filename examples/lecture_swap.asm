. Lecture 2: swap the values of ALPHA and BETA (SIC)
SWAP    START   2000
        LDA     ALPHA
        STA     GAMMA
        LDA     BETA
        STA     ALPHA
        LDA     GAMMA
        STA     BETA
        RSUB
ALPHA   WORD    10
BETA    WORD    25
GAMMA   RESW    1
        END     SWAP
