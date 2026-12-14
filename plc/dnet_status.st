GSV(WallClockTime, , LocalDateTime, DNET_Now[0]);

DNET_AnyFault := {FAULT} <> 0
              OR {SREG}.Fault
              OR {SREG}.DeviceFailure
              OR {SREG}.CommFailure
              OR {SREG}.DupNodeFail;

FOR i := 0 TO 63 DO
    n := i / {BITS};
    b := i MOD {BITS};
    DNET_Failed[i] := {FAILREG}[n].[b];

    IF DNET_Failed[i] AND NOT DNET_FailedPrev[i] THEN
        DNET_Count[i] := DNET_Count[i] + 1;
        DNET_LogIdx := (DNET_LogIdx + 1) MOD 20;
        DNET_Log[DNET_LogIdx].Node   := i;
        DNET_Log[DNET_LogIdx].Code   := {DEVSTATUS}[i];
        DNET_Log[DNET_LogIdx].Active := 1;
        COP(DNET_Now[0], DNET_Log[DNET_LogIdx].TimeOn[0], 7);
        DNET_LogPos[i] := DNET_LogIdx;
    ELSIF NOT DNET_Failed[i] AND DNET_FailedPrev[i] THEN
        p := DNET_LogPos[i];
        COP(DNET_Now[0], DNET_Log[p].TimeOff[0], 7);
        DNET_Log[p].Active := 0;
    END_IF;

    DNET_FailedPrev[i] := DNET_Failed[i];
END_FOR;

IF DNET_ResetCmd THEN
    FOR i := 0 TO 63 DO
        DNET_Count[i] := 0;
    END_FOR;
    DNET_ResetCmd := 0;
END_IF;
