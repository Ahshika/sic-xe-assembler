. Literals, LTORG, EQU and ORG (SIC/XE)
LITS    START   0
MAXLEN  EQU     5
FIRST   LDA     =C'ABC'
        STA     COPY1
        LDA     =X'000041'
        COMP    =5
        J       NEXT
        LTORG               literal pool 1: =C'ABC' =X'000041' =5
COPY1   RESW    1
NEXT    LDT     #MAXLEN
        LDCH    =C'Z'
        STCH    LAST
        RSUB
TABLE   RESB    6
TEND    EQU     *
LAST    EQU     TEND-1
        ORG     TABLE
TFIRST  RESB    1           TFIRST shares the address of TABLE
        ORG
        END     FIRST       literal pool 2: =C'Z'
