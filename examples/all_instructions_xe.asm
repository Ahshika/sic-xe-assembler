. Uses every SIC/XE instruction once (59 instructions).
. Privileged ones (HIO SIO TIO LPS SSK STI) are simulated as no-ops; SVC stops the run.
ALLINS  START   0
        J       L0
L0      LDA     #20
        ADD     #5          A = 25
        SUB     #3          A = 22
        MUL     #2          A = 44
        DIV     #4          A = 11
        AND     MASK        A = 11 & 7 = 3
        OR      #8          A = 11
        COMP    #11         CC '='
        JEQ     L1
        J       BAD
L1      JGT     BAD
        JLT     BAD
        STA     WA
        LDB     #WA
        BASE    WA
        STB     WB
        LDL     WA
        STL     WC
        LDS     #6
        STS     WD1
        LDT     #2
        STT     WE
        LDX     #0
        STX     WF
        LDCH    CH
        STCH    CHOUT
        TIX     #1          X = 1, CC '='
        TIXR    T           X = 2, CC '='
        ADDR    S,A         A = 'A' + 6
        SUBR    T,A
        MULR    T,A
        DIVR    T,A
        COMPR   A,S
        RMO     A,X
        CLEAR   X
        SHIFTL  A,8
        SHIFTR  A,8
        FLOAT
        ADDF    FONE
        SUBF    FONE
        MULF    FTWO
        DIVF    FTWO
        COMPF   FONE
        NORM
        STF     FSAVE
        LDF     FSAVE
        FIX
        STSW    WSW
        +JSUB   SUBR1
        TD      OUTDEV
        RD      INDEV
        WD      OUTDEV
        HIO
        SIO
        TIO
        LPS     WA
        SSK     WA
        STI     WA
        SVC     0
BAD     J       BAD
SUBR1   RSUB
MASK    WORD    7
CH      BYTE    C'A'
INDEV   BYTE    X'F1'
OUTDEV  BYTE    X'05'
FONE    BYTE    X'401800000000'   1.0 = 0.5 x 2^(1025-1024)
FTWO    BYTE    X'402800000000'   2.0
WA      RESW    1
WB      RESW    1
WC      RESW    1
WD1     RESW    1
WE      RESW    1
WF      RESW    1
WSW     RESW    1
CHOUT   RESB    1
FSAVE   RESB    6
        END     ALLINS
