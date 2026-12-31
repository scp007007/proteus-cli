; =====================================================================
; Digital clock - AT89C52 (STC89C52 compatible 8051 core) @ 12 MHz
; LM016L 16x2 LCD, 8-bit data on P1, RS=P2.0, E=P2.2, RW tied to GND
; Buttons (active low): P3.2 = HOUR+, P3.3 = MIN+
; Timer0 mode 1, 50 ms tick @ 12 MHz (12T), 20 ticks = 1 s
; Assemble with ASEM-51:  ASEM.EXE clock.asm
; =====================================================================

RS      BIT     P2.0
EN      BIT     P2.2
BTN_H   BIT     P3.2
BTN_M   BIT     P3.3

HOUR    DATA    30H
MIN     DATA    31H
SEC     DATA    32H
TICKS   DATA    33H
HELD_H  BIT     1
HELD_M  BIT     2
DIRTY   BIT     0               ; bit 0 of 20H

        ORG     0000H
        LJMP    START
        ORG     000BH           ; Timer0 vector
        LJMP    T0ISR

        ORG     0030H
START:  MOV     SP, #60H
        CLR     HELD_H
        CLR     HELD_M
        CLR     DIRTY
        MOV     HOUR, #0
        MOV     MIN, #0
        MOV     SEC, #0
        MOV     TICKS, #0
        MOV     TMOD, #01H      ; Timer0 mode 1 (16 bit)
        MOV     TH0, #3CH       ; 50 ms @ 12 MHz, 12T: 65536-50000
        MOV     TL0, #0B0H
        SETB    ET0
        SETB    EA
        SETB    TR0
        LCALL   LCD_INIT
        LCALL   DRAW_STATIC
        SETB    DIRTY

; ---------------------- main loop: buttons + display ----------------
MAIN:  JNB     BTN_H, DOWN_H
        JNB     HELD_H, CHK_M
        LCALL   DLY20
        JNB     BTN_H, CHK_M
        CLR     HELD_H
        SJMP    CHK_M
DOWN_H: JB      HELD_H, CHK_M
        LCALL   DLY20
        JB      BTN_H, CHK_M
        SETB    HELD_H
        CLR     EA
        INC     HOUR
        MOV     A, HOUR
        CJNE    A, #24, H_OK
        MOV     HOUR, #0
H_OK:   SETB    EA
        SETB    DIRTY
CHK_M:  JNB     BTN_M, DOWN_M
        JNB     HELD_M, DISP
        LCALL   DLY20
        JNB     BTN_M, DISP
        CLR     HELD_M
        SJMP    DISP
DOWN_M: JB      HELD_M, DISP
        LCALL   DLY20
        JB      BTN_M, DISP
        SETB    HELD_M
        CLR     EA
        INC     MIN
        MOV     A, MIN
        CJNE    A, #60, M_OK
        MOV     MIN, #0
M_OK:   SETB    EA
        SETB    DIRTY
DISP:   JNB     DIRTY, MAIN
        CLR     DIRTY
        LCALL   DRAW_TIME
        LJMP    MAIN

; ---------------------- Timer0 ISR: 20 x 50 ms = 1 s ----------------
T0ISR:  PUSH    ACC
        PUSH    PSW
        CLR     TR0
        MOV     TH0, #3CH
        MOV     TL0, #0B0H
        SETB    TR0
        INC     TICKS
        MOV     A, TICKS
        CJNE    A, #20, RESTORE
        MOV     TICKS, #0
        INC     SEC
        MOV     A, SEC
        CJNE    A, #60, T0D
        MOV     SEC, #0
        INC     MIN
        MOV     A, MIN
        CJNE    A, #60, T0D
        MOV     MIN, #0
        INC     HOUR
        MOV     A, HOUR
        CJNE    A, #24, T0D
        MOV     HOUR, #0
T0D:    SETB    DIRTY
RESTORE: POP    PSW
        POP     ACC
        RETI

; ---------------------- LCD driver (8 bit) --------------------------
LCD_INIT:
        CLR     EN
        LCALL   DLY20
        CLR     RS
        MOV     P1, #30H
        LCALL   LCD_PULSE
        LCALL   DLY50
        MOV     P1, #30H
        LCALL   LCD_PULSE
        LCALL   DLY20
        MOV     P1, #30H
        LCALL   LCD_PULSE
        LCALL   DLY20
        MOV     P1, #38H        ; 8 bit, 2 lines, 5x8
        LCALL   LCD_PULSE
        LCALL   DLY20
        MOV     P1, #0CH        ; display on, cursor off
        LCALL   LCD_PULSE
        LCALL   DLY20
        MOV     P1, #06H        ; entry mode: increment
        LCALL   LCD_PULSE
        LCALL   DLY20
        MOV     P1, #01H        ; clear display
        LCALL   LCD_PULSE
        LCALL   DLY50
        RET

LCD_PULSE:
        SETB    EN
        NOP
        NOP
        CLR     EN
        LCALL   DLY50U
        RET

LCD_CMD:                       ; command byte in ACC
        CLR     RS
        MOV     P1, A
        LCALL   LCD_PULSE
        RET

LCD_CHR:                       ; character in ACC
        SETB    RS
        MOV     P1, A
        LCALL   LCD_PULSE
        CLR     RS
        RET

LCD_POS:                       ; cursor position in ACC (80H.. or C0H..)
        ORL     A, #80H
        LCALL   LCD_CMD
        RET

DRAW_STATIC:
        MOV     A, #80H
        LCALL   LCD_POS
        MOV     R2, #0
DS1:    MOV     DPH, #HIGH(STRTAB)
        MOV     DPL, #LOW(STRTAB)
        MOV     A, R2
        MOVC    A, @A+DPTR
        JZ      DS2
        LCALL   LCD_CHR
        INC     R2
        SJMP    DS1
DS2:    MOV     A, #0C0H
        LCALL   LCD_POS
        MOV     DPTR, #PREFIX
        MOV     R2, #0
DS3:    MOV     A, R2
        MOVC    A, @A+DPTR
        LCALL   LCD_CHR
        INC     R2
        CJNE    R2, #6, DS3
        RET

DRAW_TIME:
        CLR     EA
        MOV     R3,HOUR
        MOV     R4,MIN
        MOV     R5,SEC
        SETB    EA
        MOV     A, #0C6H        ; line 2, column 7
        LCALL   LCD_POS
        MOV     A, R3
        LCALL   WR_2DIG
        MOV     A, #':'
        LCALL   LCD_CHR
        MOV     A, R4
        LCALL   WR_2DIG
        MOV     A, #':'
        LCALL   LCD_CHR
        MOV     A, R5
        LCALL   WR_2DIG
        RET

WR_2DIG:                       ; write value in ACC as 2 decimal digits
        MOV     B, #10
        DIV     AB
        PUSH    ACC
        ADD     A, #'0'
        LCALL   LCD_CHR
        POP     ACC
        MOV     A, B
        ADD     A, #'0'
        LCALL   LCD_CHR
        RET

; ---------------------- delays (12 MHz, 1 us cycle) -----------------
DLY50U:                        ; ~50 us
        MOV     R7, #25
DU1:    DJNZ    R7, DU1         ; 2 cycles x 25 = 50 us
        RET

DLY20:                         ; ~20 ms
        MOV     R6, #40
D2A:    MOV     R7, #250
D2B:    DJNZ    R7, D2B         ; 500 us
        DJNZ    R6, D2A
        RET

DLY50:                         ; ~50 ms
        MOV     R6, #100
D5A:    MOV     R7, #250
D5B:    DJNZ    R7, D5B
        DJNZ    R6, D5A
        RET

; ---------------------- strings -------------------------------------
PREFIX: DB 'TIME: '
STRTAB: DB ' Digital Clock  ', 0

        END
