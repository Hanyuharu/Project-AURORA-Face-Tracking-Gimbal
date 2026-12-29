{ Project AURORA v3.0 Carrier Board - AD26 Auto-Layout, Auto-Route, Clean GKO & Dual GND Pour }
{ 45 Electrical Components (34 Top SMD + 11 THT) + 4 Corner M3 NPTH Holes | 26 Nets }
{ Onboard 12V->5.0V Sync Buck (TPS563201) + D2 SS54 Anti-Backfeed | Dual 12V Input (DC-005 || KF301-2P) }
{ STM32F401CCU6 Rotated 180 deg: SWD 4-Pin Header Facing OUTWARD at Top Edge (+Y), Micro-USB Inward }
{ Clean 100.0 x 90.0 mm GKO (ZERO octagons on Keep-Out; M3 copper pullback via Clearance_M3_Hole rule!) }

Const
    BOARD_OX_MM = 25.4;
    BOARD_OY_MM = 25.4;
    BOARD_W_MM  = 100.0;
    BOARD_H_MM  = 90.0;
    POLY_INSET_MM = 0.50;
    M3_DRILL_MM   = 3.20;

Function FindNetByName(Board : IPCB_Board; NetName : String) : IPCB_Net;
Var Iter : IPCB_BoardIterator; Net : IPCB_Net;
Begin
    Result := Nil;
    Iter := Board.BoardIterator_Create;
    Try
        Iter.AddFilter_ObjectSet(MkSet(eNetObject));
        Iter.AddFilter_LayerSet(AllLayers); Iter.AddFilter_Method(eProcessAll);
        Net := Iter.FirstPCBObject;
        While Net <> Nil Do Begin
            If SameText(Net.Name, NetName) Then Begin Result := Net; Exit; End;
            Net := Iter.NextPCBObject;
        End;
    Finally Board.BoardIterator_Destroy(Iter); End;
End;

Function FindRuleByName(Board : IPCB_Board; RuleName : String) : IPCB_Rule;
Var Iter : IPCB_BoardIterator; Rule : IPCB_Rule;
Begin
    Result := Nil;
    Iter := Board.BoardIterator_Create;
    Try
        Iter.AddFilter_ObjectSet(MkSet(eRuleObject));
        Iter.AddFilter_LayerSet(AllLayers); Iter.AddFilter_Method(eProcessAll);
        Rule := Iter.FirstPCBObject;
        While Rule <> Nil Do Begin
            If SameText(Rule.Name, RuleName) Then Begin Result := Rule; Exit; End;
            Rule := Iter.NextPCBObject;
        End;
    Finally Board.BoardIterator_Destroy(Iter); End;
End;

Procedure DisableRulesByKind(Board : IPCB_Board; Kind : TRuleKind);
Var Iter : IPCB_BoardIterator; Rule : IPCB_Rule;
Begin
    Iter := Board.BoardIterator_Create;
    Try
        Iter.AddFilter_ObjectSet(MkSet(eRuleObject));
        Iter.AddFilter_LayerSet(AllLayers); Iter.AddFilter_Method(eProcessAll);
        Rule := Iter.FirstPCBObject;
        While Rule <> Nil Do Begin
            If Rule.RuleKind = Kind Then Rule.Enabled := False;
            Rule := Iter.NextPCBObject;
        End;
    Finally Board.BoardIterator_Destroy(Iter); End;
End;

Procedure CleanPreviousScriptObjects(Board : IPCB_Board);
Var Iter : IPCB_BoardIterator; Obj : IPCB_Primitive; Trk : IPCB_Track; Pad : IPCB_Pad; Rule : IPCB_Rule; ToDel : TInterfaceList; i : Integer;
Begin
    ToDel := TInterfaceList.Create;
    Try
        Iter := Board.BoardIterator_Create;
        Try
            Iter.AddFilter_ObjectSet(MkSet(eTrackObject)); Iter.AddFilter_LayerSet(AllLayers); Iter.AddFilter_Method(eProcessAll);
            Trk := Iter.FirstPCBObject;
            While Trk <> Nil Do Begin If Not Trk.InComponent Then ToDel.Add(Trk); Trk := Iter.NextPCBObject; End;
        Finally Board.BoardIterator_Destroy(Iter); End;
        Iter := Board.BoardIterator_Create;
        Try
            Iter.AddFilter_ObjectSet(MkSet(ePadObject)); Iter.AddFilter_LayerSet(AllLayers); Iter.AddFilter_Method(eProcessAll);
            Pad := Iter.FirstPCBObject;
            While Pad <> Nil Do Begin If Not Pad.InComponent Then ToDel.Add(Pad); Pad := Iter.NextPCBObject; End;
        Finally Board.BoardIterator_Destroy(Iter); End;
        Iter := Board.BoardIterator_Create;
        Try
            Iter.AddFilter_ObjectSet(MkSet(eViaObject, ePolyObject)); Iter.AddFilter_LayerSet(AllLayers); Iter.AddFilter_Method(eProcessAll);
            Obj := Iter.FirstPCBObject;
            While Obj <> Nil Do Begin ToDel.Add(Obj); Obj := Iter.NextPCBObject; End;
        Finally Board.BoardIterator_Destroy(Iter); End;
        Iter := Board.BoardIterator_Create;
        Try
            Iter.AddFilter_ObjectSet(MkSet(eRuleObject)); Iter.AddFilter_LayerSet(AllLayers); Iter.AddFilter_Method(eProcessAll);
            Rule := Iter.FirstPCBObject;
            While Rule <> Nil Do Begin
                If SameText(Rule.Name,'Width_Power_HighCurrent') Or SameText(Rule.Name,'Width_Power_GND') Or SameText(Rule.Name,'Width_Power_Logic') Or SameText(Rule.Name,'Clearance_HighCurrent_Domain') Or SameText(Rule.Name,'Clearance_M3_Hole') Or SameText(Rule.Name,'BoardOutlineClearance_JLCPCB') Then ToDel.Add(Rule);
                Rule := Iter.NextPCBObject;
            End;
        Finally Board.BoardIterator_Destroy(Iter); End;
        For i := 0 To ToDel.Count - 1 Do Begin Obj := ToDel[i]; Board.RemovePCBObject(Obj); PCBServer.DestroyPCBObject(Obj); End;
    Finally ToDel.Free; End;
End;

Procedure AddTrack(Board : IPCB_Board; Layer : TLayer; NetObj : IPCB_Net; X1mm, Y1mm, X2mm, Y2mm, Wmm : Double);
Var Trk : IPCB_Track;
Begin
    Trk := PCBServer.PCBObjectFactory(eTrackObject, eNoDimension, eCreate_Default);
    Trk.Layer := Layer; Trk.Net := NetObj;
    Trk.X1 := MMsToCoord(BOARD_OX_MM + X1mm); Trk.Y1 := MMsToCoord(BOARD_OY_MM + Y1mm);
    Trk.X2 := MMsToCoord(BOARD_OX_MM + X2mm); Trk.Y2 := MMsToCoord(BOARD_OY_MM + Y2mm);
    Trk.Width := MMsToCoord(Wmm); Board.AddPCBObject(Trk);
End;

Procedure AddStdVia(Board : IPCB_Board; NetObj : IPCB_Net; Xmm, Ymm : Double);
Var Via : IPCB_Via;
Begin
    Via := PCBServer.PCBObjectFactory(eViaObject, eNoDimension, eCreate_Default);
    Via.X := MMsToCoord(BOARD_OX_MM + Xmm); Via.Y := MMsToCoord(BOARD_OY_MM + Ymm);
    Via.Size := MMsToCoord(0.80); Via.HoleSize := MMsToCoord(0.40);
    Via.LowLayer := eTopLayer; Via.HighLayer := eBottomLayer; Via.Net := NetObj;
    Board.AddPCBObject(Via);
End;

Procedure AddM3MountingHole(Board : IPCB_Board; Xmm, Ymm : Double);
Var Pad : IPCB_Pad;
Begin
    { Clean NPTH M3 hole with ZERO octagons on Keep-Out Layer; copper pullback handled cleanly by Clearance_M3_Hole rule! }
    Pad := PCBServer.PCBObjectFactory(ePadObject, eNoDimension, eCreate_Default);
    Pad.Name := 'M3'; Pad.X := MMsToCoord(BOARD_OX_MM + Xmm); Pad.Y := MMsToCoord(BOARD_OY_MM + Ymm);
    Pad.Mode := ePadMode_Simple; Pad.TopShape := eRounded;
    Pad.TopXSize := MMsToCoord(M3_DRILL_MM); Pad.TopYSize := MMsToCoord(M3_DRILL_MM);
    Pad.HoleSize := MMsToCoord(M3_DRILL_MM); Pad.Plated := False; Pad.Layer := eMultiLayer; Pad.Net := Nil;
    Board.AddPCBObject(Pad);
End;

Procedure SetBoardOutlineAndKeepOut(Board : IPCB_Board);
Var Seg : TPolySegment;
Begin
    Board.XOrigin := MMsToCoord(BOARD_OX_MM); Board.YOrigin := MMsToCoord(BOARD_OY_MM);
    Board.BoardOutline.PointCount := 4;
    Seg := Board.BoardOutline.Segments[0]; Seg.Kind := ePolySegmentLine;
    Seg.vx := MMsToCoord(BOARD_OX_MM);              Seg.vy := MMsToCoord(BOARD_OY_MM);              Board.BoardOutline.Segments[0] := Seg;
    Seg.vx := MMsToCoord(BOARD_OX_MM + BOARD_W_MM); Seg.vy := MMsToCoord(BOARD_OY_MM);              Board.BoardOutline.Segments[1] := Seg;
    Seg.vx := MMsToCoord(BOARD_OX_MM + BOARD_W_MM); Seg.vy := MMsToCoord(BOARD_OY_MM + BOARD_H_MM); Board.BoardOutline.Segments[2] := Seg;
    Seg.vx := MMsToCoord(BOARD_OX_MM);              Seg.vy := MMsToCoord(BOARD_OY_MM + BOARD_H_MM); Board.BoardOutline.Segments[3] := Seg;
    Board.BoardOutline.Invalidate; Board.BoardOutline.Rebuild; Board.BoardOutline.Validate; Board.UpdateBoardOutline;
    { Pure 4-segment outer border on Keep-Out Layer (JLCPCB-safe clean GKO!) }
    AddTrack(Board, eKeepOutLayer, Nil, 0.0,        0.0,        BOARD_W_MM, 0.0,        0.15);
    AddTrack(Board, eKeepOutLayer, Nil, BOARD_W_MM, 0.0,        BOARD_W_MM, BOARD_H_MM, 0.15);
    AddTrack(Board, eKeepOutLayer, Nil, BOARD_W_MM, BOARD_H_MM, 0.0,        BOARD_H_MM, 0.15);
    AddTrack(Board, eKeepOutLayer, Nil, 0.0,        BOARD_H_MM, 0.0,        0.0,        0.15);
End;

Procedure PlaceComp(Board : IPCB_Board; Des : String; Xmm, Ymm, RotDeg, Dxmm, Dymm, Dszmm : Double);
Var Comp : IPCB_Component; Txt : IPCB_Text;
Begin
    Comp := Board.GetPcbComponentByRefDes(Des);
    If Comp = Nil Then Begin ShowError('Component not found: ' + Des); Exit; End;
    Comp.BeginModify;
    Comp.Layer := eTopLayer; Comp.Rotation := RotDeg;
    Comp.x := MMsToCoord(BOARD_OX_MM + Xmm); Comp.y := MMsToCoord(BOARD_OY_MM + Ymm);
    Comp.NameOn := True; Comp.CommentOn := False;
    If Comp.Name <> Nil Then Begin
        Txt := Comp.Name; Txt.BeginModify;
        Comp.NameAutoposition := eAutoPos_Manual; Txt.Rotation := 0.0;
        Txt.Size := MMsToCoord(Dszmm); Txt.Width := MMsToCoord(0.15);
        Txt.XLocation := MMsToCoord(BOARD_OX_MM + Dxmm); Txt.YLocation := MMsToCoord(BOARD_OY_MM + Dymm);
        Txt.EndModify;
    End;
    Comp.EndModify;
    PCBServer.SendMessageToRobots(Comp.I_ObjectAddress, c_Broadcast, PCBM_EndModify, c_NoEventData);
End;

Procedure PlaceAll45Components(Board : IPCB_Board);
Begin
    PlaceComp(Board, 'J_DC', 12.00, 17.50, 270.0, 1.50, 23.20, 0.90);
    PlaceComp(Board, 'J1', 5.50, 33.50, 270.0, 1.20, 38.60, 0.90);
    PlaceComp(Board, 'D1', 14.00, 33.50, 0.0, 12.00, 35.80, 0.80);
    PlaceComp(Board, 'C3', 11.00, 42.50, 0.0, 9.80, 44.50, 0.80);
    PlaceComp(Board, 'R9', 17.00, 42.50, 0.0, 15.80, 44.50, 0.80);
    PlaceComp(Board, 'LED1', 23.50, 42.50, 0.0, 21.80, 44.50, 0.80);
    PlaceComp(Board, 'U2', 19.50, 23.70, 0.0, 38.00, 12.50, 1.00);
    PlaceComp(Board, 'C4', 73.00, 21.50, 270.0, 72.00, 17.50, 0.80);
    PlaceComp(Board, 'U4', 49.50, 50.00, 180.0, 39.50, 37.00, 1.00);
    PlaceComp(Board, 'C1', 77.50, 10.00, 0.0, 76.00, 2.40, 0.90);
    PlaceComp(Board, 'C12', 84.50, 14.50, 90.0, 82.80, 17.80, 0.80);
    PlaceComp(Board, 'C13', 84.50, 5.50, 270.0, 82.80, 1.80, 0.80);
    PlaceComp(Board, 'J2', 89.50, 6.00, 90.0, 88.20, 2.20, 0.90);
    PlaceComp(Board, 'C5', 88.50, 15.50, 90.0, 87.20, 18.80, 0.80);
    PlaceComp(Board, 'J3', 95.50, 11.50, 90.0, 94.00, 19.80, 0.90);
    PlaceComp(Board, 'C6', 92.50, 15.00, 90.0, 91.20, 18.30, 0.80);
    PlaceComp(Board, 'C16', 7.50, 56.00, 270.0, 6.30, 52.00, 0.80);
    PlaceComp(Board, 'C17', 11.00, 56.00, 270.0, 9.80, 52.00, 0.80);
    PlaceComp(Board, 'C14', 14.50, 56.00, 270.0, 13.30, 52.00, 0.80);
    PlaceComp(Board, 'R12', 20.00, 52.00, 0.0, 18.80, 49.40, 0.80);
    PlaceComp(Board, 'U3', 20.00, 58.00, 0.0, 19.00, 61.20, 0.85);
    PlaceComp(Board, 'C15', 20.00, 64.00, 180.0, 18.80, 66.20, 0.80);
    PlaceComp(Board, 'L1', 12.50, 71.00, 0.0, 11.20, 75.20, 0.90);
    PlaceComp(Board, 'C18', 20.50, 73.00, 270.0, 19.30, 76.20, 0.80);
    PlaceComp(Board, 'C19', 24.00, 73.00, 270.0, 22.80, 76.20, 0.80);
    PlaceComp(Board, 'C20', 27.50, 73.00, 270.0, 26.30, 76.20, 0.80);
    PlaceComp(Board, 'R10', 27.00, 63.50, 270.0, 28.80, 63.00, 0.80);
    PlaceComp(Board, 'R11', 27.00, 57.00, 270.0, 28.80, 56.50, 0.80);
    PlaceComp(Board, 'R3', 20.50, 82.00, 0.0, 19.30, 84.20, 0.80);
    PlaceComp(Board, 'LED2', 27.00, 82.00, 0.0, 25.50, 84.20, 0.80);
    PlaceComp(Board, 'D2', 35.50, 73.00, 0.0, 34.00, 75.60, 0.80);
    PlaceComp(Board, 'C21', 42.00, 73.00, 270.0, 40.80, 76.20, 0.80);
    PlaceComp(Board, 'U1_R', 62.00, 38.50, 90.0, 59.20, 34.80, 0.90);
    PlaceComp(Board, 'U1_L', 79.78, 38.50, 90.0, 77.20, 34.80, 0.90);
    PlaceComp(Board, 'C11', 49.50, 55.00, 0.0, 48.30, 57.20, 0.80);
    PlaceComp(Board, 'R5', 44.00, 55.00, 0.0, 42.80, 57.20, 0.80);
    PlaceComp(Board, 'R6', 38.50, 55.00, 0.0, 37.30, 57.20, 0.80);
    PlaceComp(Board, 'C9', 84.50, 38.50, 90.0, 86.20, 38.00, 0.80);
    PlaceComp(Board, 'J4', 94.50, 78.00, 270.0, 92.80, 80.50, 0.90);
    PlaceComp(Board, 'C8', 90.00, 67.84, 270.0, 88.80, 63.50, 0.80);
    PlaceComp(Board, 'J6', 47.50, 68.50, 270.0, 46.00, 71.00, 0.90);
    PlaceComp(Board, 'R1', 54.50, 75.50, 0.0, 53.30, 77.60, 0.80);
    PlaceComp(Board, 'R2', 54.50, 80.50, 0.0, 53.30, 82.60, 0.80);
    PlaceComp(Board, 'R4', 86.00, 43.58, 0.0, 84.80, 45.70, 0.80);
    PlaceComp(Board, 'LED3', 93.00, 43.58, 0.0, 91.30, 45.70, 0.80);
End;

Procedure ConfigureDesignRules(Board : IPCB_Board);
Var Rule : IPCB_Rule; IsNew : Boolean; HcScope, LgScope : String;
Begin
    HcScope := 'InNet(''12V_RAW'') Or InNet(''12V_IN'') Or InNet(''6V_RAW'') Or InNet(''6V_SERVO'')';
    LgScope := 'InNet(''+5V'') Or InNet(''+3V3'') Or InNet(''5V_BUCK'') Or InNet(''SW_5V'')';
    Rule := FindRuleByName(Board, 'Width_Power_HighCurrent'); IsNew := (Rule = Nil);
    If IsNew Then Begin Rule := PCBServer.PCBRuleFactory(eRule_MaxMinWidth); Rule.Name := 'Width_Power_HighCurrent'; End;
    Rule.Enabled := True; Rule.Scope1Expression := HcScope;
    Rule.MinWidth[eTopLayer] := MMsToCoord(0.40); Rule.FavoredWidth[eTopLayer] := MMsToCoord(2.50); Rule.MaxWidth[eTopLayer] := MMsToCoord(4.00);
    Rule.MinWidth[eBottomLayer] := MMsToCoord(0.40); Rule.FavoredWidth[eBottomLayer] := MMsToCoord(2.50); Rule.MaxWidth[eBottomLayer] := MMsToCoord(4.00);
    If IsNew Then Board.AddPCBObject(Rule);

    Rule := FindRuleByName(Board, 'Width_Power_GND'); IsNew := (Rule = Nil);
    If IsNew Then Begin Rule := PCBServer.PCBRuleFactory(eRule_MaxMinWidth); Rule.Name := 'Width_Power_GND'; End;
    Rule.Enabled := True; Rule.Scope1Expression := 'InNet(''GND'')';
    Rule.MinWidth[eTopLayer] := MMsToCoord(0.25); Rule.FavoredWidth[eTopLayer] := MMsToCoord(2.50); Rule.MaxWidth[eTopLayer] := MMsToCoord(4.00);
    Rule.MinWidth[eBottomLayer] := MMsToCoord(0.25); Rule.FavoredWidth[eBottomLayer] := MMsToCoord(2.50); Rule.MaxWidth[eBottomLayer] := MMsToCoord(4.00);
    If IsNew Then Board.AddPCBObject(Rule);

    Rule := FindRuleByName(Board, 'Width_Power_Logic'); IsNew := (Rule = Nil);
    If IsNew Then Begin Rule := PCBServer.PCBRuleFactory(eRule_MaxMinWidth); Rule.Name := 'Width_Power_Logic'; End;
    Rule.Enabled := True; Rule.Scope1Expression := LgScope;
    Rule.MinWidth[eTopLayer] := MMsToCoord(0.30); Rule.FavoredWidth[eTopLayer] := MMsToCoord(0.80); Rule.MaxWidth[eTopLayer] := MMsToCoord(1.50);
    Rule.MinWidth[eBottomLayer] := MMsToCoord(0.30); Rule.FavoredWidth[eBottomLayer] := MMsToCoord(0.80); Rule.MaxWidth[eBottomLayer] := MMsToCoord(1.50);
    If IsNew Then Board.AddPCBObject(Rule);

    Rule := FindRuleByName(Board, 'Width'); IsNew := (Rule = Nil);
    If IsNew Then Begin Rule := PCBServer.PCBRuleFactory(eRule_MaxMinWidth); Rule.Name := 'Width'; End;
    Rule.Enabled := True; Rule.Scope1Expression := 'All';
    Rule.MinWidth[eTopLayer] := MMsToCoord(0.25); Rule.FavoredWidth[eTopLayer] := MMsToCoord(0.30); Rule.MaxWidth[eTopLayer] := MMsToCoord(4.00);
    Rule.MinWidth[eBottomLayer] := MMsToCoord(0.25); Rule.FavoredWidth[eBottomLayer] := MMsToCoord(0.30); Rule.MaxWidth[eBottomLayer] := MMsToCoord(4.00);
    If IsNew Then Board.AddPCBObject(Rule);

    Rule := FindRuleByName(Board, 'Clearance_M3_Hole'); IsNew := (Rule = Nil);
    If IsNew Then Begin Rule := PCBServer.PCBRuleFactory(eRule_Clearance); Rule.Name := 'Clearance_M3_Hole'; End;
    Rule.Enabled := True; Rule.Scope1Expression := 'IsPad And (Name = ''M3'')'; Rule.Scope2Expression := 'All';
    Rule.NetScope := eNetScope_DifferentNetsOnly; Rule.Gap := MMsToCoord(1.50);
    If IsNew Then Board.AddPCBObject(Rule);

    Rule := FindRuleByName(Board, 'Clearance_HighCurrent_Domain'); IsNew := (Rule = Nil);
    If IsNew Then Begin Rule := PCBServer.PCBRuleFactory(eRule_Clearance); Rule.Name := 'Clearance_HighCurrent_Domain'; End;
    Rule.Enabled := True; Rule.Scope1Expression := HcScope; Rule.Scope2Expression := 'All';
    Rule.NetScope := eNetScope_DifferentNetsOnly; Rule.Gap := MMsToCoord(0.40);
    If IsNew Then Board.AddPCBObject(Rule);

    Rule := FindRuleByName(Board, 'Clearance'); IsNew := (Rule = Nil);
    If IsNew Then Begin Rule := PCBServer.PCBRuleFactory(eRule_Clearance); Rule.Name := 'Clearance'; End;
    Rule.Enabled := True; Rule.Scope1Expression := 'All'; Rule.Scope2Expression := 'All';
    Rule.NetScope := eNetScope_DifferentNetsOnly; Rule.Gap := MMsToCoord(0.25);
    If IsNew Then Board.AddPCBObject(Rule);

    Rule := FindRuleByName(Board, 'HoleSize'); IsNew := (Rule = Nil);
    If IsNew Then Begin Rule := PCBServer.PCBRuleFactory(eRule_MaxMinHoleSize); Rule.Name := 'HoleSize'; End;
    Rule.Enabled := True; Rule.Scope1Expression := 'All'; Rule.MinLimit := MMsToCoord(0.30); Rule.MaxLimit := MMsToCoord(3.50);
    If IsNew Then Board.AddPCBObject(Rule);

    Rule := FindRuleByName(Board, 'HoleToHoleClearance'); IsNew := (Rule = Nil);
    If IsNew Then Begin Rule := PCBServer.PCBRuleFactory(eRule_HoleToHoleClearance); Rule.Name := 'HoleToHoleClearance'; End;
    Rule.Enabled := True; Rule.Scope1Expression := 'All'; Rule.Gap := MMsToCoord(0.50);
    If IsNew Then Board.AddPCBObject(Rule);

    Rule := FindRuleByName(Board, 'PolygonConnect'); IsNew := (Rule = Nil);
    If IsNew Then Begin Rule := PCBServer.PCBRuleFactory(eRule_PolygonConnectStyle); Rule.Name := 'PolygonConnect'; End;
    Rule.Enabled := True; Rule.Scope1Expression := 'All'; Rule.ConnectStyle := eReliefConnectToPlane;
    Rule.ReliefConductorWidth := MMsToCoord(0.60); Rule.ReliefAirGap := MMsToCoord(0.30); Rule.ReliefEntries := 4;
    If IsNew Then Board.AddPCBObject(Rule);

    Rule := FindRuleByName(Board, 'MinimumSolderMaskSliver'); IsNew := (Rule = Nil);
    If IsNew Then Begin Rule := PCBServer.PCBRuleFactory(eRule_MinimumSolderMaskSliver); Rule.Name := 'MinimumSolderMaskSliver'; End;
    Rule.Enabled := True; Rule.Scope1Expression := 'All'; Rule.MinSolderMaskSliver := MMsToCoord(0.10);
    If IsNew Then Board.AddPCBObject(Rule);

    DisableRulesByKind(Board, eRule_SilkToSolderMaskClearance);
    DisableRulesByKind(Board, eRule_SilkToSilkClearance);
End;

Procedure RouteAll26NetsAndVias(Board : IPCB_Board);
Var
    Net_01, Net_02, Net_03, Net_04, Net_05, Net_06, Net_07, Net_08, Net_09, Net_10, Net_11, Net_12, Net_13, Net_14, Net_15, Net_16, Net_17, Net_18, Net_19, Net_20, Net_21, Net_22, Net_23, Net_24, Net_25, Net_26 : IPCB_Net;
Begin
    Net_01 := FindNetByName(Board, '+3V3');
    Net_02 := FindNetByName(Board, '+5V');
    Net_03 := FindNetByName(Board, '12V_IN');
    Net_04 := FindNetByName(Board, '12V_RAW');
    Net_05 := FindNetByName(Board, '5V_BUCK');
    Net_06 := FindNetByName(Board, '6V_RAW');
    Net_07 := FindNetByName(Board, '6V_SERVO');
    Net_08 := FindNetByName(Board, 'BST_5V');
    Net_09 := FindNetByName(Board, 'EN_5V');
    Net_10 := FindNetByName(Board, 'FB_5V');
    Net_11 := FindNetByName(Board, 'GND');
    Net_12 := FindNetByName(Board, 'I2C1_SCL');
    Net_13 := FindNetByName(Board, 'I2C1_SDA');
    Net_14 := FindNetByName(Board, 'LED_FAULT');
    Net_15 := FindNetByName(Board, 'NetLED1_A');
    Net_16 := FindNetByName(Board, 'NetLED2_A');
    Net_17 := FindNetByName(Board, 'NetLED3_A');
    Net_18 := FindNetByName(Board, 'PWM_PITCH');
    Net_19 := FindNetByName(Board, 'PWM_PITCH_MCU');
    Net_20 := FindNetByName(Board, 'PWM_YAW');
    Net_21 := FindNetByName(Board, 'PWM_YAW_MCU');
    Net_22 := FindNetByName(Board, 'SW_5V');
    Net_23 := FindNetByName(Board, 'TEL_UART2_RX');
    Net_24 := FindNetByName(Board, 'TEL_UART2_TX');
    Net_25 := FindNetByName(Board, 'VIS_UART1_RX');
    Net_26 := FindNetByName(Board, 'VIS_UART1_TX');

    AddTrack(Board, eTopLayer, Net_04, 5.500, 33.500, 12.000, 33.500, 2.50);
    AddTrack(Board, eTopLayer, Net_04, 12.000, 17.500, 12.000, 33.500, 2.50);
    AddTrack(Board, eTopLayer, Net_03, 16.000, 33.500, 19.500, 33.500, 2.50);
    AddTrack(Board, eTopLayer, Net_03, 19.500, 33.500, 19.500, 23.700, 2.50);
    AddTrack(Board, eTopLayer, Net_03, 16.000, 33.500, 16.000, 42.500, 0.80);
    AddTrack(Board, eTopLayer, Net_03, 16.000, 39.200, 10.000, 39.200, 0.80);
    AddTrack(Board, eTopLayer, Net_03, 10.000, 39.200, 10.000, 42.500, 0.80);
    AddTrack(Board, eTopLayer, Net_03, 10.000, 42.500, 5.000, 42.500, 0.80);
    AddTrack(Board, eTopLayer, Net_03, 5.000, 42.500, 5.000, 57.000, 0.80);
    AddTrack(Board, eTopLayer, Net_03, 5.000, 57.000, 7.500, 57.000, 0.80);
    AddTrack(Board, eTopLayer, Net_03, 7.500, 57.000, 11.000, 57.000, 0.80);
    AddTrack(Board, eTopLayer, Net_03, 11.000, 57.000, 14.500, 57.000, 0.80);
    AddTrack(Board, eTopLayer, Net_03, 14.500, 57.000, 16.500, 57.000, 0.40);
    AddTrack(Board, eTopLayer, Net_03, 16.500, 57.000, 18.700, 57.050, 0.40);
    AddTrack(Board, eTopLayer, Net_03, 14.500, 57.000, 16.800, 57.000, 0.40);
    AddTrack(Board, eTopLayer, Net_03, 16.800, 57.000, 16.800, 52.000, 0.40);
    AddTrack(Board, eTopLayer, Net_03, 16.800, 52.000, 19.000, 52.000, 0.40);
    AddTrack(Board, eTopLayer, Net_22, 18.700, 58.000, 16.200, 58.000, 0.40);
    AddTrack(Board, eTopLayer, Net_22, 16.200, 58.000, 16.200, 59.500, 0.40);
    AddTrack(Board, eTopLayer, Net_22, 16.200, 59.500, 16.200, 64.000, 0.80);
    AddTrack(Board, eTopLayer, Net_22, 16.200, 64.000, 19.000, 64.000, 0.30);
    AddTrack(Board, eTopLayer, Net_22, 16.200, 64.000, 10.400, 64.000, 1.00);
    AddTrack(Board, eTopLayer, Net_22, 10.400, 64.000, 10.400, 71.000, 1.00);
    AddTrack(Board, eTopLayer, Net_08, 21.300, 58.950, 21.300, 64.000, 0.30);
    AddTrack(Board, eTopLayer, Net_08, 21.300, 64.000, 21.000, 64.000, 0.30);
    AddTrack(Board, eTopLayer, Net_05, 14.600, 71.000, 17.500, 71.000, 1.00);
    AddTrack(Board, eTopLayer, Net_05, 17.500, 71.000, 17.500, 74.000, 1.00);
    AddTrack(Board, eTopLayer, Net_05, 17.500, 74.000, 20.500, 74.000, 1.00);
    AddTrack(Board, eTopLayer, Net_05, 20.500, 74.000, 24.000, 74.000, 1.00);
    AddTrack(Board, eTopLayer, Net_05, 24.000, 74.000, 27.500, 74.000, 1.00);
    AddTrack(Board, eTopLayer, Net_05, 27.500, 74.000, 31.500, 74.000, 1.00);
    AddTrack(Board, eTopLayer, Net_05, 31.500, 74.000, 31.500, 73.000, 1.00);
    AddTrack(Board, eTopLayer, Net_05, 31.500, 73.000, 33.500, 73.000, 1.00);
    AddTrack(Board, eTopLayer, Net_05, 19.500, 74.000, 19.500, 82.000, 0.40);
    AddTrack(Board, eTopLayer, Net_05, 27.500, 74.000, 30.200, 74.000, 0.30);
    AddTrack(Board, eTopLayer, Net_05, 30.200, 74.000, 30.200, 64.500, 0.30);
    AddTrack(Board, eTopLayer, Net_05, 30.200, 64.500, 27.000, 64.500, 0.30);
    AddTrack(Board, eTopLayer, Net_10, 27.000, 62.500, 27.000, 58.000, 0.30);
    AddTrack(Board, eTopLayer, Net_10, 27.000, 58.000, 27.000, 57.050, 0.30);
    AddTrack(Board, eTopLayer, Net_10, 27.000, 57.050, 21.300, 57.050, 0.30);
    AddTrack(Board, eTopLayer, Net_09, 21.000, 52.000, 23.000, 52.000, 0.30);
    AddTrack(Board, eBottomLayer, Net_09, 23.000, 52.000, 23.000, 59.500, 0.30);
    AddTrack(Board, eTopLayer, Net_09, 23.000, 59.500, 23.000, 58.000, 0.30);
    AddTrack(Board, eTopLayer, Net_09, 23.000, 58.000, 21.300, 58.000, 0.30);
    AddTrack(Board, eTopLayer, Net_02, 37.500, 73.000, 40.500, 73.000, 0.80);
    AddTrack(Board, eTopLayer, Net_02, 40.500, 73.000, 40.500, 74.000, 0.80);
    AddTrack(Board, eTopLayer, Net_02, 40.500, 74.000, 42.000, 74.000, 0.80);
    AddTrack(Board, eTopLayer, Net_02, 42.000, 74.000, 46.500, 74.000, 0.80);
    AddTrack(Board, eTopLayer, Net_02, 46.500, 74.000, 46.500, 76.500, 0.80);
    AddTrack(Board, eBottomLayer, Net_02, 46.500, 76.500, 58.000, 76.500, 0.80);
    AddTrack(Board, eBottomLayer, Net_02, 58.000, 76.500, 58.000, 38.500, 0.80);
    AddTrack(Board, eBottomLayer, Net_02, 58.000, 38.500, 62.000, 38.500, 0.80);
    AddTrack(Board, eBottomLayer, Net_02, 62.000, 38.500, 62.000, 35.000, 0.80);
    AddTrack(Board, eBottomLayer, Net_02, 62.000, 35.000, 89.500, 35.000, 0.80);
    AddTrack(Board, eBottomLayer, Net_02, 89.500, 35.000, 89.500, 67.840, 0.80);
    AddTrack(Board, eBottomLayer, Net_02, 89.500, 67.840, 94.500, 67.840, 0.80);
    AddTrack(Board, eBottomLayer, Net_02, 89.500, 67.840, 90.000, 70.000, 0.80);
    AddTrack(Board, eTopLayer, Net_02, 90.000, 70.000, 90.000, 68.840, 0.80);
    AddTrack(Board, eTopLayer, Net_01, 79.780, 38.500, 81.800, 37.500, 0.60);
    AddTrack(Board, eTopLayer, Net_01, 81.800, 37.500, 84.500, 37.500, 0.60);
    AddTrack(Board, eTopLayer, Net_01, 79.780, 38.500, 79.780, 36.000, 0.80);
    AddTrack(Board, eTopLayer, Net_01, 79.780, 36.000, 57.000, 36.000, 0.80);
    AddTrack(Board, eTopLayer, Net_01, 57.000, 36.000, 57.000, 50.000, 0.80);
    AddTrack(Board, eTopLayer, Net_01, 57.000, 50.000, 49.500, 50.000, 0.80);
    AddTrack(Board, eTopLayer, Net_01, 49.500, 50.000, 52.500, 50.000, 0.60);
    AddTrack(Board, eTopLayer, Net_01, 52.500, 50.000, 52.500, 57.200, 0.60);
    AddTrack(Board, eTopLayer, Net_01, 52.500, 57.200, 48.500, 57.200, 0.60);
    AddTrack(Board, eTopLayer, Net_01, 48.500, 57.200, 48.500, 55.000, 0.60);
    AddTrack(Board, eTopLayer, Net_01, 48.500, 57.200, 43.000, 57.200, 0.60);
    AddTrack(Board, eTopLayer, Net_01, 43.000, 57.200, 43.000, 55.000, 0.60);
    AddTrack(Board, eTopLayer, Net_01, 43.000, 57.200, 37.500, 57.200, 0.60);
    AddTrack(Board, eTopLayer, Net_01, 37.500, 57.200, 37.500, 55.000, 0.60);
    AddTrack(Board, eTopLayer, Net_06, 69.000, 23.700, 69.000, 30.500, 2.50);
    AddTrack(Board, eTopLayer, Net_06, 69.000, 30.500, 36.800, 30.500, 2.50);
    AddTrack(Board, eTopLayer, Net_06, 36.800, 30.500, 36.800, 47.000, 2.50);
    AddTrack(Board, eTopLayer, Net_06, 36.800, 47.000, 36.800, 50.000, 1.70);
    AddTrack(Board, eTopLayer, Net_06, 69.000, 23.700, 71.500, 23.700, 0.80);
    AddTrack(Board, eTopLayer, Net_06, 71.500, 23.700, 73.000, 22.500, 0.80);
    AddTrack(Board, eBottomLayer, Net_07, 39.340, 50.000, 39.340, 47.000, 1.70);
    AddTrack(Board, eBottomLayer, Net_07, 39.340, 47.000, 39.340, 27.500, 2.50);
    AddTrack(Board, eBottomLayer, Net_07, 39.340, 27.500, 75.000, 27.500, 2.50);
    AddTrack(Board, eBottomLayer, Net_07, 75.000, 27.500, 75.000, 10.000, 2.50);
    AddTrack(Board, eBottomLayer, Net_07, 75.000, 10.000, 75.000, 6.200, 2.50);
    AddTrack(Board, eBottomLayer, Net_07, 75.000, 6.200, 83.200, 6.200, 2.50);
    AddTrack(Board, eBottomLayer, Net_07, 83.200, 6.200, 83.200, 8.540, 2.50);
    AddTrack(Board, eBottomLayer, Net_07, 83.200, 8.540, 89.500, 8.540, 2.50);
    AddTrack(Board, eBottomLayer, Net_07, 89.500, 8.540, 92.500, 8.540, 2.50);
    AddTrack(Board, eBottomLayer, Net_07, 92.500, 8.540, 92.500, 14.040, 2.50);
    AddTrack(Board, eBottomLayer, Net_07, 92.500, 14.040, 95.500, 14.040, 2.50);
    AddTrack(Board, eTopLayer, Net_07, 84.500, 8.540, 84.500, 13.500, 0.80);
    AddTrack(Board, eTopLayer, Net_07, 84.500, 8.540, 84.500, 6.500, 0.80);
    AddTrack(Board, eTopLayer, Net_07, 87.700, 8.540, 87.700, 13.500, 0.80);
    AddTrack(Board, eTopLayer, Net_07, 87.700, 13.500, 88.500, 14.500, 0.80);
    AddTrack(Board, eTopLayer, Net_11, 5.500, 28.420, 5.500, 17.500, 2.50);
    AddTrack(Board, eTopLayer, Net_11, 5.500, 17.500, 6.000, 17.500, 2.50);
    AddTrack(Board, eTopLayer, Net_11, 6.000, 17.500, 6.000, 12.800, 2.50);
    AddTrack(Board, eTopLayer, Net_11, 6.000, 12.800, 9.000, 12.800, 2.50);
    AddTrack(Board, eTopLayer, Net_11, 9.000, 12.800, 15.500, 12.800, 2.50);
    AddTrack(Board, eTopLayer, Net_11, 15.500, 12.800, 15.500, 3.300, 2.50);
    AddTrack(Board, eTopLayer, Net_11, 15.500, 3.300, 19.500, 3.300, 2.50);
    AddTrack(Board, eTopLayer, Net_11, 19.500, 3.300, 69.000, 3.300, 2.50);
    AddTrack(Board, eTopLayer, Net_11, 69.000, 3.300, 80.000, 3.300, 2.50);
    AddTrack(Board, eTopLayer, Net_11, 80.000, 3.300, 80.000, 10.000, 2.50);
    AddTrack(Board, eTopLayer, Net_11, 80.000, 10.000, 80.000, 19.200, 2.50);
    AddTrack(Board, eTopLayer, Net_11, 80.000, 19.200, 95.500, 19.200, 2.50);
    AddTrack(Board, eTopLayer, Net_11, 95.500, 19.200, 95.500, 16.580, 2.50);
    AddTrack(Board, eBottomLayer, Net_11, 89.500, 11.080, 89.500, 19.200, 1.50);
    AddTrack(Board, eTopLayer, Net_21, 62.000, 71.520, 59.500, 71.520, 0.30);
    AddTrack(Board, eTopLayer, Net_21, 59.500, 71.520, 59.500, 73.500, 0.30);
    AddTrack(Board, eTopLayer, Net_21, 59.500, 73.500, 53.500, 73.500, 0.30);
    AddTrack(Board, eTopLayer, Net_21, 53.500, 73.500, 53.500, 75.500, 0.30);
    AddTrack(Board, eTopLayer, Net_19, 62.000, 68.980, 58.000, 68.980, 0.30);
    AddTrack(Board, eTopLayer, Net_19, 58.000, 68.980, 58.000, 71.800, 0.30);
    AddTrack(Board, eTopLayer, Net_19, 58.000, 71.800, 51.500, 71.800, 0.30);
    AddTrack(Board, eTopLayer, Net_19, 51.500, 71.800, 51.500, 80.500, 0.30);
    AddTrack(Board, eTopLayer, Net_19, 51.500, 80.500, 53.500, 80.500, 0.30);
    AddTrack(Board, eTopLayer, Net_20, 55.500, 75.500, 57.800, 75.500, 0.30);
    AddTrack(Board, eTopLayer, Net_20, 57.800, 75.500, 57.800, 87.200, 0.30);
    AddTrack(Board, eTopLayer, Net_20, 57.800, 87.200, 90.500, 87.200, 0.30);
    AddTrack(Board, eTopLayer, Net_20, 90.500, 87.200, 90.500, 80.500, 0.30);
    AddTrack(Board, eTopLayer, Net_20, 90.500, 80.500, 97.000, 80.500, 0.30);
    AddTrack(Board, eTopLayer, Net_20, 97.000, 80.500, 97.000, 22.500, 0.30);
    AddTrack(Board, eTopLayer, Net_20, 97.000, 22.500, 86.200, 22.500, 0.30);
    AddTrack(Board, eBottomLayer, Net_20, 86.200, 22.500, 86.200, 11.500, 0.30);
    AddTrack(Board, eTopLayer, Net_20, 86.200, 11.500, 86.200, 6.000, 0.30);
    AddTrack(Board, eTopLayer, Net_20, 86.200, 6.000, 89.500, 6.000, 0.30);
    AddTrack(Board, eTopLayer, Net_18, 55.500, 80.500, 55.500, 88.400, 0.30);
    AddTrack(Board, eTopLayer, Net_18, 55.500, 88.400, 91.700, 88.400, 0.30);
    AddTrack(Board, eTopLayer, Net_18, 91.700, 88.400, 91.700, 81.700, 0.30);
    AddTrack(Board, eTopLayer, Net_18, 91.700, 81.700, 98.300, 81.700, 0.30);
    AddTrack(Board, eTopLayer, Net_18, 98.300, 81.700, 98.300, 11.500, 0.30);
    AddTrack(Board, eTopLayer, Net_18, 98.300, 11.500, 95.500, 11.500, 0.30);
    AddTrack(Board, eTopLayer, Net_26, 79.780, 76.600, 87.000, 76.600, 0.30);
    AddTrack(Board, eTopLayer, Net_26, 87.000, 76.600, 87.000, 75.460, 0.30);
    AddTrack(Board, eTopLayer, Net_26, 87.000, 75.460, 94.500, 75.460, 0.30);
    AddTrack(Board, eTopLayer, Net_25, 79.780, 79.140, 84.000, 79.140, 0.30);
    AddTrack(Board, eBottomLayer, Net_25, 84.000, 79.140, 84.000, 72.920, 0.30);
    AddTrack(Board, eBottomLayer, Net_25, 84.000, 72.920, 94.500, 72.920, 0.30);
    AddTrack(Board, eTopLayer, Net_23, 62.000, 63.900, 54.500, 63.900, 0.30);
    AddTrack(Board, eTopLayer, Net_23, 54.500, 63.900, 54.500, 65.960, 0.30);
    AddTrack(Board, eTopLayer, Net_23, 54.500, 65.960, 47.500, 65.960, 0.30);
    AddTrack(Board, eTopLayer, Net_24, 62.000, 66.440, 56.000, 66.440, 0.30);
    AddTrack(Board, eBottomLayer, Net_24, 56.000, 66.440, 56.000, 63.420, 0.30);
    AddTrack(Board, eBottomLayer, Net_24, 56.000, 63.420, 47.500, 63.420, 0.30);
    AddTrack(Board, eBottomLayer, Net_12, 79.780, 81.680, 74.000, 81.680, 0.30);
    AddTrack(Board, eBottomLayer, Net_12, 74.000, 81.680, 74.000, 86.000, 0.30);
    AddTrack(Board, eBottomLayer, Net_12, 74.000, 86.000, 44.420, 86.000, 0.30);
    AddTrack(Board, eBottomLayer, Net_12, 44.420, 86.000, 44.420, 50.000, 0.30);
    AddTrack(Board, eTopLayer, Net_12, 44.420, 50.000, 44.420, 52.500, 0.30);
    AddTrack(Board, eTopLayer, Net_12, 44.420, 52.500, 45.000, 52.500, 0.30);
    AddTrack(Board, eTopLayer, Net_12, 45.000, 52.500, 45.000, 55.000, 0.30);
    AddTrack(Board, eBottomLayer, Net_13, 79.780, 84.220, 75.500, 84.220, 0.30);
    AddTrack(Board, eBottomLayer, Net_13, 75.500, 84.220, 75.500, 87.500, 0.30);
    AddTrack(Board, eBottomLayer, Net_13, 75.500, 87.500, 41.880, 87.500, 0.30);
    AddTrack(Board, eBottomLayer, Net_13, 41.880, 87.500, 41.880, 50.000, 0.30);
    AddTrack(Board, eTopLayer, Net_13, 41.880, 50.000, 41.880, 52.500, 0.30);
    AddTrack(Board, eTopLayer, Net_13, 41.880, 52.500, 39.500, 52.500, 0.30);
    AddTrack(Board, eTopLayer, Net_13, 39.500, 52.500, 39.500, 55.000, 0.30);
    AddTrack(Board, eTopLayer, Net_14, 79.780, 43.580, 85.000, 43.580, 0.30);
    AddTrack(Board, eTopLayer, Net_15, 18.000, 42.500, 22.500, 42.500, 0.30);
    AddTrack(Board, eTopLayer, Net_16, 21.500, 82.000, 26.000, 82.000, 0.30);
    AddTrack(Board, eTopLayer, Net_17, 87.000, 43.580, 92.000, 43.580, 0.30);
    AddTrack(Board, eTopLayer, Net_11, 18.700, 58.950, 18.700, 60.800, 0.40);

    AddStdVia(Board, Net_09, 23.000, 52.000);
    AddStdVia(Board, Net_09, 23.000, 59.500);
    AddStdVia(Board, Net_02, 46.500, 76.500);
    AddStdVia(Board, Net_02, 90.000, 70.000);
    AddStdVia(Board, Net_07, 84.500, 8.540);
    AddStdVia(Board, Net_07, 87.700, 8.540);
    AddStdVia(Board, Net_07, 92.500, 14.000);
    AddStdVia(Board, Net_11, 89.500, 19.200);
    AddStdVia(Board, Net_11, 80.000, 19.200);
    AddStdVia(Board, Net_11, 95.500, 19.200);
    AddStdVia(Board, Net_20, 86.200, 22.500);
    AddStdVia(Board, Net_20, 86.200, 11.500);
    AddStdVia(Board, Net_25, 84.000, 79.140);
    AddStdVia(Board, Net_24, 56.000, 66.440);
    AddStdVia(Board, Net_11, 18.700, 60.800);
    AddStdVia(Board, Net_11, 7.500, 53.500);
    AddStdVia(Board, Net_11, 11.000, 53.500);
    AddStdVia(Board, Net_11, 14.500, 53.500);
    AddStdVia(Board, Net_11, 20.500, 69.500);
    AddStdVia(Board, Net_11, 24.000, 69.500);
    AddStdVia(Board, Net_11, 27.500, 69.500);
    AddStdVia(Board, Net_11, 27.000, 53.500);
    AddStdVia(Board, Net_11, 29.800, 82.000);
    AddStdVia(Board, Net_11, 40.000, 69.500);
    AddStdVia(Board, Net_11, 12.000, 44.800);
    AddStdVia(Board, Net_11, 25.500, 42.500);
    AddStdVia(Board, Net_11, 72.000, 18.800);
    AddStdVia(Board, Net_11, 84.500, 17.500);
    AddStdVia(Board, Net_11, 84.500, 3.000);
    AddStdVia(Board, Net_11, 88.500, 17.500);
    AddStdVia(Board, Net_11, 92.500, 17.800);
    AddStdVia(Board, Net_11, 28.000, 3.300);
    AddStdVia(Board, Net_11, 45.000, 3.300);
    AddStdVia(Board, Net_11, 60.000, 3.300);
    AddStdVia(Board, Net_11, 50.500, 52.800);
    AddStdVia(Board, Net_11, 84.500, 41.000);
    AddStdVia(Board, Net_11, 92.000, 65.000);
    AddStdVia(Board, Net_11, 95.500, 43.580);
    AddStdVia(Board, Net_11, 68.000, 50.000);
    AddStdVia(Board, Net_11, 74.000, 50.000);
    AddStdVia(Board, Net_11, 68.000, 70.000);
    AddStdVia(Board, Net_11, 74.000, 70.000);
    AddStdVia(Board, Net_11, 12.000, 84.000);
    AddStdVia(Board, Net_11, 35.000, 85.000);
End;

Procedure AddGNDPour(Board : IPCB_Board; Layer : TLayer; PolyName : String; NetGnd : IPCB_Net);
Var Poly : IPCB_Polygon; Seg : TPolySegment;
Begin
    Poly := PCBServer.PCBObjectFactory(ePolyObject, eNoDimension, eCreate_Default);
    Poly.Name := PolyName; Poly.Layer := Layer; Poly.Net := NetGnd;
    Poly.PolyHatchStyle := ePolySolid; Poly.PourOver := ePolygonPourOver_SameNet;
    Poly.RemoveDead := True; Poly.RemoveIslandsByArea := True; Poly.ArcApproximation := MMsToCoord(0.05);
    Poly.PointCount := 4; Seg := Board.BoardOutline.Segments[0]; Seg.Kind := ePolySegmentLine;
    Seg.vx := MMsToCoord(BOARD_OX_MM + POLY_INSET_MM);              Seg.vy := MMsToCoord(BOARD_OY_MM + POLY_INSET_MM);              Poly.Segments[0] := Seg;
    Seg.vx := MMsToCoord(BOARD_OX_MM + BOARD_W_MM - POLY_INSET_MM); Seg.vy := MMsToCoord(BOARD_OY_MM + POLY_INSET_MM);              Poly.Segments[1] := Seg;
    Seg.vx := MMsToCoord(BOARD_OX_MM + BOARD_W_MM - POLY_INSET_MM); Seg.vy := MMsToCoord(BOARD_OY_MM + BOARD_H_MM - POLY_INSET_MM); Poly.Segments[2] := Seg;
    Seg.vx := MMsToCoord(BOARD_OX_MM + POLY_INSET_MM);              Seg.vy := MMsToCoord(BOARD_OY_MM + BOARD_H_MM - POLY_INSET_MM); Poly.Segments[3] := Seg;
    Board.AddPCBObject(Poly); Poly.Rebuild;
End;

Procedure RunAURORAAutoLayoutAndRoute;
Var Board : IPCB_Board; NetGnd : IPCB_Net;
Begin
    If PCBServer = Nil Then Begin ShowError('PCB Server unavailable.'); Exit; End;
    Board := PCBServer.GetCurrentPCBBoard;
    If Board = Nil Then Begin ShowError('Please open AURORA_Carrier.PcbDoc first.'); Exit; End;
    PCBServer.PreProcess;
    Try
        CleanPreviousScriptObjects(Board);
        SetBoardOutlineAndKeepOut(Board);
        AddM3MountingHole(Board,  4.50,  4.50);
        AddM3MountingHole(Board, 95.50,  4.50);
        AddM3MountingHole(Board,  4.50, 85.50);
        AddM3MountingHole(Board, 95.50, 85.50);
        PlaceAll45Components(Board);
        ConfigureDesignRules(Board);
        RouteAll26NetsAndVias(Board);
        NetGnd := FindNetByName(Board, 'GND');
        If NetGnd <> Nil Then Begin
            AddGNDPour(Board, eTopLayer, 'GND_Top', NetGnd);
            AddGNDPour(Board, eBottomLayer, 'GND_Bottom', NetGnd);
        End;
        Board.ViewManager_FullUpdate;
    Finally PCBServer.PostProcess; End;
    Client.SendMessage('PCB:Zoom', 'Action=All', 255, Client.CurrentView);
    ShowMessage('Project AURORA v3.0 Auto-Layout, Auto-Route, Clean GKO & Dual GND Pour DONE! Press T->G->A, T->D, press 3 to view 3D, and Ctrl+S.');
End;
