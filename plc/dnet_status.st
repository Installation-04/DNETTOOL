GSV(WallClockTime, , LocalDateTime, DNET_Now[0]);

DNET_AnyFault := {SCANNER}:I.Fault <> 0
              OR {SCANNER}:I.StatusRegister.Fault
              OR {SCANNER}:I.StatusRegister.DeviceFailure
              OR {SCANNER}:I.StatusRegister.CommFailure
              OR {SCANNER}:I.StatusRegister.DupNodeFail;

FOR i := 0 TO 63 DO
    n := i / 8;
    b := i MOD 8;
    DNET_Failed[i] := {SCANNER}:I.Status.DeviceFailureRegister[n].[b];

    IF DNET_Failed[i] AND NOT DNET_FailedPrev[i] THEN
        DNET_Count[i] := DNET_Count[i] + 1;
        DNET_LogIdx := (DNET_LogIdx + 1) MOD 20;
        DNET_Log[DNET_LogIdx].Node   := i;
        DNET_Log[DNET_LogIdx].Code   := {SCANNER}:I.Status.DeviceStatus[i];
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
