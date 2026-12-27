{ Project AURORA v2.3 Carrier Board - AD26 Auto-Layout, Auto-Route, Rules & Dual GND Pour }
{ Streamlined "Plan A + JLCPCB Economic Single-Sided SMT": 28 electrical components + 4 corner M3 NPTH holes }
{ Usage: Open AURORA_Carrier.PcbDoc, then File -> Run Script -> RunAURORAAutoLayoutAndRoute }
{ Matches AURORA_SI_PI_Analysis_Report.md & JLCPCB 2-layer standard manufacturing rules 100% }

Const
    BOARD_OX_MM          = 25.4;
    BOARD_OY_MM          = 25.4;
    BOARD_W_MM           = 100.0;
    BOARD_H_MM           = 90.0;
    POLY_INSET_MM        = 0.50;

    { Rule constants - 100% parity with AURORA_SI_PI_Analysis_Report.md }
    W_HC_MIN_MM          = 0.60;
    W_HC_FAV_MM          = 2.50;
    W_HC_MAX_MM          = 4.00;
    W_GND_MIN_MM         = 0.25;
    W_GND_FAV_MM         = 2.50;
    W_GND_MAX_MM         = 4.00;
    W_LOGIC_MIN_MM       = 0.50;
    W_LOGIC_FAV_MM       = 0.80;
    W_LOGIC_MAX_MM       = 1.50;
    W_SIG_MIN_MM         = 0.25;
    W_SIG_FAV_MM         = 0.30;
    W_SIG_MAX_MM         = 4.00;

    CLR_HC_MM            = 0.40;
    CLR_GEN_MM           = 0.25;
    VIA_HOLE_MM          = 0.40;
    VIA_HOLE_MIN_MM      = 0.30;
    VIA_HOLE_MAX_MM      = 0.60;
    VIA_PAD_MM           = 0.80;
    VIA_PAD_MIN_MM       = 0.60;
    VIA_PAD_MAX_MM       = 1.20;
    HOLE_MIN_MM          = 0.30;
    HOLE_MAX_MM          = 3.50;
    HOLE_TO_HOLE_MM      = 0.50;
    EDGE_CLR_MM          = 0.50;
    POLY_SPOKE_W_MM      = 0.60;
    POLY_AIR_GAP_MM      = 0.30;
    MASK_SLIVER_MM       = 0.10;
    SILK_TO_SILK_MM      = 0.15;
    COMP_CLR_MM          = 0.25;

    M3_DRILL_MM          = 3.20;
    M3_KEEPOUT_R_MM      = 3.55;

Function FindNetByName(Board : IPCB_Board; NetName : String) : IPCB_Net;
Var
    Iter : IPCB_BoardIterator;
    Net  : IPCB_Net;
Begin
    Result := Nil;
    Iter := Board.BoardIterator_Create;
    Try
        Iter.AddFilter_ObjectSet(MkSet(eNetObject));
        Iter.AddFilter_LayerSet(AllLayers);
        Iter.AddFilter_Method(eProcessAll);
        Net := Iter.FirstPCBObject;
        While Net <> Nil Do
        Begin
            If SameText(Net.Name, NetName) Then
            Begin
                Result := Net;
                Exit;
            End;
            Net := Iter.NextPCBObject;
        End;
    Finally
        Board.BoardIterator_Destroy(Iter);
    End;
End;

Function FindRuleByName(Board : IPCB_Board; RuleName : String) : IPCB_Rule;
Var
    Iter : IPCB_BoardIterator;
    Rule : IPCB_Rule;
Begin
    Result := Nil;
    Iter := Board.BoardIterator_Create;
    Try
        Iter.AddFilter_ObjectSet(MkSet(eRuleObject));
        Iter.AddFilter_LayerSet(AllLayers);
        Iter.AddFilter_Method(eProcessAll);
        Rule := Iter.FirstPCBObject;
        While Rule <> Nil Do
        Begin
            If SameText(Rule.Name, RuleName) Then
            Begin
                Result := Rule;
                Exit;
            End;
            Rule := Iter.NextPCBObject;
        End;
    Finally
        Board.BoardIterator_Destroy(Iter);
    End;
End;

Procedure DisableRulesByKind(Board : IPCB_Board; Kind : TRuleKind);
Var
    Iter : IPCB_BoardIterator;
    Rule : IPCB_Rule;
Begin
    Iter := Board.BoardIterator_Create;
    Try
        Iter.AddFilter_ObjectSet(MkSet(eRuleObject));
        Iter.AddFilter_LayerSet(AllLayers);
        Iter.AddFilter_Method(eProcessAll);
        Rule := Iter.FirstPCBObject;
        While Rule <> Nil Do
        Begin
            If Rule.RuleKind = Kind Then
                Rule.Enabled := False;
            Rule := Iter.NextPCBObject;
        End;
    Finally
        Board.BoardIterator_Destroy(Iter);
    End;
End;

Procedure MoveDesignator(Board : IPCB_Board; Des : String; Xmm, Ymm, Sizemm : Double);
Var
    Comp : IPCB_Component;
    Txt  : IPCB_Text;
Begin
    Comp := Board.GetPcbComponentByRefDes(Des);
    If (Comp = Nil) Or (Comp.Name = Nil) Then Exit;

    Txt := Comp.Name;
    Comp.BeginModify;
    Txt.BeginModify;
    Comp.NameAutoposition := eAutoPos_Manual;
    Txt.Rotation          := 0.0;
    Txt.Size              := MMsToCoord(Sizemm);
    Txt.Width             := MMsToCoord(0.15);
    Txt.XLocation         := MMsToCoord(BOARD_OX_MM + Xmm);
    Txt.YLocation         := MMsToCoord(BOARD_OY_MM + Ymm);
    Txt.EndModify;
    Comp.EndModify;
    PCBServer.SendMessageToRobots(Comp.I_ObjectAddress, c_Broadcast, PCBM_EndModify, c_NoEventData);
End;

Function IsScriptManagedRule(RuleName : String) : Boolean;
Begin
    Result := SameText(RuleName, 'Width_Power_HighCurrent')
           Or SameText(RuleName, 'Width_Power_GND')
           Or SameText(RuleName, 'Width_Power_Logic')
           Or SameText(RuleName, 'Clearance_HighCurrent_Domain')
           Or SameText(RuleName, 'BoardOutlineClearance_JLCPCB');
End;

Function IsScriptManagedClass(ClassName : String) : Boolean;
Begin
    Result := SameText(ClassName, 'Power_HighCurrent')
           Or SameText(ClassName, 'Power_Logic')
           Or SameText(ClassName, 'Signal_I2C')
           Or SameText(ClassName, 'Signal_I2C_SWD')
           Or SameText(ClassName, 'Signal_Logic');
End;

Procedure CleanPreviousScriptObjects(Board : IPCB_Board);
Var
    Iter   : IPCB_BoardIterator;
    Obj    : IPCB_Primitive;
    Trk    : IPCB_Track;
    Pad    : IPCB_Pad;
    Rule   : IPCB_Rule;
    Cls    : IPCB_ObjectClass;
    ToDel  : TInterfaceList;
    i      : Integer;
Begin
    ToDel := TInterfaceList.Create;
    Try
        { 1a. Collect free copper/keepout tracks (preserve component-owned silkscreen) }
        Iter := Board.BoardIterator_Create;
        Try
            Iter.AddFilter_ObjectSet(MkSet(eTrackObject));
            Iter.AddFilter_LayerSet(AllLayers);
            Iter.AddFilter_Method(eProcessAll);
            Trk := Iter.FirstPCBObject;
            While Trk <> Nil Do
            Begin
                If Not Trk.InComponent Then
                    ToDel.Add(Trk);
                Trk := Iter.NextPCBObject;
            End;
        Finally
            Board.BoardIterator_Destroy(Iter);
        End;

        { 1b. Collect free pads (corner M3 NPTH mounting holes) }
        Iter := Board.BoardIterator_Create;
        Try
            Iter.AddFilter_ObjectSet(MkSet(ePadObject));
            Iter.AddFilter_LayerSet(AllLayers);
            Iter.AddFilter_Method(eProcessAll);
            Pad := Iter.FirstPCBObject;
            While Pad <> Nil Do
            Begin
                If Not Pad.InComponent Then
                    ToDel.Add(Pad);
                Pad := Iter.NextPCBObject;
            End;
        Finally
            Board.BoardIterator_Destroy(Iter);
        End;

        { 1c. Collect vias and polygons }
        Iter := Board.BoardIterator_Create;
        Try
            Iter.AddFilter_ObjectSet(MkSet(eViaObject, ePolyObject));
            Iter.AddFilter_LayerSet(AllLayers);
            Iter.AddFilter_Method(eProcessAll);
            Obj := Iter.FirstPCBObject;
            While Obj <> Nil Do
            Begin
                ToDel.Add(Obj);
                Obj := Iter.NextPCBObject;
            End;
        Finally
            Board.BoardIterator_Destroy(Iter);
        End;

        { 2. Collect script-managed custom rules }
        Iter := Board.BoardIterator_Create;
        Try
            Iter.AddFilter_ObjectSet(MkSet(eRuleObject));
            Iter.AddFilter_LayerSet(AllLayers);
            Iter.AddFilter_Method(eProcessAll);
            Rule := Iter.FirstPCBObject;
            While Rule <> Nil Do
            Begin
                If IsScriptManagedRule(Rule.Name) Then
                    ToDel.Add(Rule);
                Rule := Iter.NextPCBObject;
            End;
        Finally
            Board.BoardIterator_Destroy(Iter);
        End;

        { 3. Collect script-managed net classes }
        Iter := Board.BoardIterator_Create;
        Try
            Iter.AddFilter_ObjectSet(MkSet(eClassObject));
            Iter.AddFilter_LayerSet(AllLayers);
            Iter.AddFilter_Method(eProcessAll);
            Cls := Iter.FirstPCBObject;
            While Cls <> Nil Do
            Begin
                If IsScriptManagedClass(Cls.Name) Then
                    ToDel.Add(Cls);
                Cls := Iter.NextPCBObject;
            End;
        Finally
            Board.BoardIterator_Destroy(Iter);
        End;

        { 4. Remove collected objects safely after iteration }
        For i := 0 To ToDel.Count - 1 Do
        Begin
            Obj := ToDel[i];
            Board.RemovePCBObject(Obj);
            PCBServer.DestroyPCBObject(Obj);
        End;
    Finally
        ToDel.Free;
    End;
End;

Procedure AddTrack(Board : IPCB_Board; Layer : TLayer; NetObj : IPCB_Net; X1mm, Y1mm, X2mm, Y2mm, Wmm : Double);
Var
    Trk : IPCB_Track;
Begin
    Trk := PCBServer.PCBObjectFactory(eTrackObject, eNoDimension, eCreate_Default);
    Trk.Layer := Layer;
    Trk.Net   := NetObj;
    Trk.X1    := MMsToCoord(BOARD_OX_MM + X1mm);
    Trk.Y1    := MMsToCoord(BOARD_OY_MM + Y1mm);
    Trk.X2    := MMsToCoord(BOARD_OX_MM + X2mm);
    Trk.Y2    := MMsToCoord(BOARD_OY_MM + Y2mm);
    Trk.Width := MMsToCoord(Wmm);
    Board.AddPCBObject(Trk);
End;

Procedure AddVia(Board : IPCB_Board; NetObj : IPCB_Net; Xmm, Ymm, Padmm, Holemm : Double);
Var
    Via : IPCB_Via;
Begin
    Via := PCBServer.PCBObjectFactory(eViaObject, eNoDimension, eCreate_Default);
    Via.X         := MMsToCoord(BOARD_OX_MM + Xmm);
    Via.Y         := MMsToCoord(BOARD_OY_MM + Ymm);
    Via.Size      := MMsToCoord(Padmm);
    Via.HoleSize  := MMsToCoord(Holemm);
    Via.LowLayer  := eTopLayer;
    Via.HighLayer := eBottomLayer;
    Via.Net       := NetObj;
    Board.AddPCBObject(Via);
End;

Procedure AddStdVia(Board : IPCB_Board; NetObj : IPCB_Net; Xmm, Ymm : Double);
Begin
    AddVia(Board, NetObj, Xmm, Ymm, VIA_PAD_MM, VIA_HOLE_MM);
End;

Procedure AddM3MountingHole(Board : IPCB_Board; Xmm, Ymm : Double);
Var
    Pad : IPCB_Pad;
    R   : Double;
    D   : Double;
Begin
    Pad := PCBServer.PCBObjectFactory(ePadObject, eNoDimension, eCreate_Default);
    Pad.Name     := 'M3';
    Pad.X        := MMsToCoord(BOARD_OX_MM + Xmm);
    Pad.Y        := MMsToCoord(BOARD_OY_MM + Ymm);
    Pad.Mode     := ePadMode_Simple;
    Pad.TopShape := eRounded;
    Pad.TopXSize := MMsToCoord(M3_DRILL_MM);
    Pad.TopYSize := MMsToCoord(M3_DRILL_MM);
    Pad.HoleSize := MMsToCoord(M3_DRILL_MM);
    Pad.Plated   := False;
    Pad.Layer    := eMultiLayer;
    Pad.Net      := Nil;
    Board.AddPCBObject(Pad);

    { Octagonal Keep-Out ring (R = 3.55 mm; apothem 3.28 + 0.075 + 0.25 = 3.605 mm copper pull-back) }
    R := M3_KEEPOUT_R_MM;
    D := R * 0.70710678;
    AddTrack(Board, eKeepOutLayer, Nil, Xmm + R, Ymm,     Xmm + D, Ymm + D, 0.15);
    AddTrack(Board, eKeepOutLayer, Nil, Xmm + D, Ymm + D, Xmm,     Ymm + R, 0.15);
    AddTrack(Board, eKeepOutLayer, Nil, Xmm,     Ymm + R, Xmm - D, Ymm + D, 0.15);
    AddTrack(Board, eKeepOutLayer, Nil, Xmm - D, Ymm + D, Xmm - R, Ymm,     0.15);
    AddTrack(Board, eKeepOutLayer, Nil, Xmm - R, Ymm,     Xmm - D, Ymm - D, 0.15);
    AddTrack(Board, eKeepOutLayer, Nil, Xmm - D, Ymm - D, Xmm,     Ymm - R, 0.15);
    AddTrack(Board, eKeepOutLayer, Nil, Xmm,     Ymm - R, Xmm + D, Ymm - D, 0.15);
    AddTrack(Board, eKeepOutLayer, Nil, Xmm + D, Ymm - D, Xmm + R, Ymm,     0.15);
End;

Procedure PlaceCornerM3MountingHoles(Board : IPCB_Board);
Begin
    AddM3MountingHole(Board,  4.50,  4.50);
    AddM3MountingHole(Board, 95.50,  4.50);
    AddM3MountingHole(Board,  4.50, 85.50);
    AddM3MountingHole(Board, 95.50, 85.50);
End;

Procedure SetBoardOutlineAndKeepOut(Board : IPCB_Board);
Var
    Seg : TPolySegment;
Begin
    Board.XOrigin := MMsToCoord(BOARD_OX_MM);
    Board.YOrigin := MMsToCoord(BOARD_OY_MM);

    Board.BoardOutline.PointCount := 4;
    Seg := Board.BoardOutline.Segments[0];
    Seg.Kind := ePolySegmentLine;

    Seg.vx := MMsToCoord(BOARD_OX_MM);
    Seg.vy := MMsToCoord(BOARD_OY_MM);
    Board.BoardOutline.Segments[0] := Seg;

    Seg.vx := MMsToCoord(BOARD_OX_MM + BOARD_W_MM);
    Seg.vy := MMsToCoord(BOARD_OY_MM);
    Board.BoardOutline.Segments[1] := Seg;

    Seg.vx := MMsToCoord(BOARD_OX_MM + BOARD_W_MM);
    Seg.vy := MMsToCoord(BOARD_OY_MM + BOARD_H_MM);
    Board.BoardOutline.Segments[2] := Seg;

    Seg.vx := MMsToCoord(BOARD_OX_MM);
    Seg.vy := MMsToCoord(BOARD_OY_MM + BOARD_H_MM);
    Board.BoardOutline.Segments[3] := Seg;

    Board.BoardOutline.Invalidate;
    Board.BoardOutline.Rebuild;
    Board.BoardOutline.Validate;
    Board.UpdateBoardOutline;

    { Keep-Out boundary tracks matching 100.0 x 90.0 mm board outline }
    AddTrack(Board, eKeepOutLayer, Nil, 0.0,        0.0,        BOARD_W_MM, 0.0,        0.15);
    AddTrack(Board, eKeepOutLayer, Nil, BOARD_W_MM, 0.0,        BOARD_W_MM, BOARD_H_MM, 0.15);
    AddTrack(Board, eKeepOutLayer, Nil, BOARD_W_MM, BOARD_H_MM, 0.0,        BOARD_H_MM, 0.15);
    AddTrack(Board, eKeepOutLayer, Nil, 0.0,        BOARD_H_MM, 0.0,        0.0,        0.15);
End;

Procedure PlaceComp(Board : IPCB_Board; Des : String; Xmm, Ymm, RotDeg : Double);
Var
    Comp : IPCB_Component;
Begin
    Comp := Board.GetPcbComponentByRefDes(Des);
    If Comp = Nil Then
    Begin
        ShowError('Component not found on AURORA_Carrier.PcbDoc: ' + Des);
        Exit;
    End;

    Comp.BeginModify;
    Comp.Layer     := eTopLayer;
    Comp.Rotation  := RotDeg;
    Comp.x         := MMsToCoord(BOARD_OX_MM + Xmm);
    Comp.y         := MMsToCoord(BOARD_OY_MM + Ymm);
    Comp.NameOn    := True;
    Comp.CommentOn := False;
    If Comp.Name <> Nil Then
        Comp.Name.Size := MMsToCoord(1.0);
    Comp.EndModify;
    PCBServer.SendMessageToRobots(Comp.I_ObjectAddress, c_Broadcast, PCBM_EndModify, c_NoEventData);
End;

Procedure PlaceAll28Components(Board : IPCB_Board);
Begin
    { High-Current Power & Servo Domain (Bottom Strip: J1 -> D1 -> U2 -> U4 -> C1/C12/C13 -> J2/J3) }
    PlaceComp(Board, 'J1',      5.50, 19.00, 270.0);
    PlaceComp(Board, 'D1',      5.50, 26.50,  90.0);
    PlaceComp(Board, 'C3',     12.00, 27.30,   0.0);
    PlaceComp(Board, 'R9',     18.00, 27.30,   0.0);
    PlaceComp(Board, 'LED1',   24.50, 27.30,   0.0);
    PlaceComp(Board, 'U2',     12.60, 23.70,   0.0);
    PlaceComp(Board, 'C4',     66.15, 21.50, 270.0);
    PlaceComp(Board, 'U4',     59.20, 48.00, 180.0);
    PlaceComp(Board, 'C1',     72.50, 10.00,   0.0);
    PlaceComp(Board, 'C12',    80.50, 13.00,  90.0);
    PlaceComp(Board, 'C13',    83.50,  6.00, 270.0);
    PlaceComp(Board, 'J2',     88.00,  6.00,  90.0);
    PlaceComp(Board, 'C5',     84.50, 13.00,  90.0);
    PlaceComp(Board, 'J3',     95.50, 11.50,  90.0);
    PlaceComp(Board, 'C6',     91.80, 13.50, 270.0);

    { Logic Domain & Domain-Bridging Components (Upper Half) }
    PlaceComp(Board, 'C11',    59.20, 52.30,   0.0);
    PlaceComp(Board, 'R5',     53.50, 52.30,   0.0);
    PlaceComp(Board, 'R6',     48.00, 52.30,   0.0);

    { STM32F401CCU6 19-Pin Sockets: exact 17.78 mm spacing (700 mil), Rot=270, Micro-USB +Y, >=12 mm SWD clear below }
    PlaceComp(Board, 'U1_L',   70.90, 83.20, 270.0);
    PlaceComp(Board, 'U1_R',   88.68, 83.20, 270.0);

    PlaceComp(Board, 'C9',     66.40, 83.20, 270.0);
    PlaceComp(Board, 'J4',     55.00, 82.00, 270.0);
    PlaceComp(Board, 'C8',     50.50, 72.00,  90.0);
    PlaceComp(Board, 'R4',     48.00, 62.00, 180.0);
    PlaceComp(Board, 'LED3',   41.00, 62.00, 180.0);
    PlaceComp(Board, 'J6',     95.50, 62.00, 270.0);
    PlaceComp(Board, 'R1',     95.50, 49.50, 270.0);
    PlaceComp(Board, 'R2',     95.50, 44.50, 270.0);

    { Explicit non-overlapping placement of all 28 designators (0 Silk-to-Silk DRC violations) }
    MoveDesignator(Board, 'J1',    1.50,  9.50, 0.90);
    MoveDesignator(Board, 'D1',    1.50, 26.20, 0.80);
    MoveDesignator(Board, 'C3',   10.80, 29.20, 0.80);
    MoveDesignator(Board, 'R9',   16.80, 29.20, 0.80);
    MoveDesignator(Board, 'LED1', 22.80, 29.20, 0.80);
    MoveDesignator(Board, 'U2',   33.00, 13.00, 1.00);
    MoveDesignator(Board, 'C4',   65.30, 17.50, 0.80);
    MoveDesignator(Board, 'U4',   50.00, 36.00, 1.00);
    MoveDesignator(Board, 'C1',   71.50,  2.50, 0.90);
    MoveDesignator(Board, 'C12',  79.00, 16.00, 0.80);
    MoveDesignator(Board, 'C13',  82.00,  2.20, 0.80);
    MoveDesignator(Board, 'J2',   87.00,  2.50, 0.90);
    MoveDesignator(Board, 'C5',   83.50, 16.00, 0.80);
    MoveDesignator(Board, 'J3',   94.50, 19.20, 0.90);
    MoveDesignator(Board, 'C6',   90.80, 16.50, 0.80);
    MoveDesignator(Board, 'C11',  58.00, 54.50, 0.80);
    MoveDesignator(Board, 'R5',   52.50, 54.50, 0.80);
    MoveDesignator(Board, 'R6',   47.00, 54.50, 0.80);
    MoveDesignator(Board, 'U1_L', 69.20, 85.80, 0.90);
    MoveDesignator(Board, 'U1_R', 87.00, 85.80, 0.90);
    MoveDesignator(Board, 'C9',   65.20, 86.20, 0.80);
    MoveDesignator(Board, 'J4',   54.00, 84.80, 0.90);
    MoveDesignator(Board, 'C8',   49.50, 75.00, 0.80);
    MoveDesignator(Board, 'R4',   46.80, 64.00, 0.80);
    MoveDesignator(Board, 'LED3', 39.20, 64.00, 0.80);
    MoveDesignator(Board, 'J6',   94.50, 64.50, 0.90);
    MoveDesignator(Board, 'R1',   94.50, 52.20, 0.80);
    MoveDesignator(Board, 'R2',   94.50, 40.80, 0.80);
End;

Procedure CreateNetClasses(Board : IPCB_Board);
Var
    Cls : IPCB_ObjectClass;
Begin
    Cls := PCBServer.PCBClassFactoryByClassMember(eClassMemberKind_Net);
    Cls.Name := 'Power_HighCurrent';
    Cls.AddMemberByName('12V_RAW');
    Cls.AddMemberByName('12V_IN');
    Cls.AddMemberByName('6V_RAW');
    Cls.AddMemberByName('6V_SERVO');
    Board.AddPCBObject(Cls);

    Cls := PCBServer.PCBClassFactoryByClassMember(eClassMemberKind_Net);
    Cls.Name := 'Power_Logic';
    Cls.AddMemberByName('+5V');
    Cls.AddMemberByName('+3V3');
    Board.AddPCBObject(Cls);

    Cls := PCBServer.PCBClassFactoryByClassMember(eClassMemberKind_Net);
    Cls.Name := 'Signal_I2C';
    Cls.AddMemberByName('I2C1_SCL');
    Cls.AddMemberByName('I2C1_SDA');
    Board.AddPCBObject(Cls);

    Cls := PCBServer.PCBClassFactoryByClassMember(eClassMemberKind_Net);
    Cls.Name := 'Signal_Logic';
    Cls.AddMemberByName('PWM_YAW_MCU');
    Cls.AddMemberByName('PWM_YAW');
    Cls.AddMemberByName('PWM_PITCH_MCU');
    Cls.AddMemberByName('PWM_PITCH');
    Cls.AddMemberByName('VIS_UART1_TX');
    Cls.AddMemberByName('VIS_UART1_RX');
    Cls.AddMemberByName('TEL_UART2_TX');
    Cls.AddMemberByName('TEL_UART2_RX');
    Cls.AddMemberByName('LED_FAULT');
    Cls.AddMemberByName('NetLED1_A');
    Cls.AddMemberByName('NetLED3_A');
    Board.AddPCBObject(Cls);
End;

Procedure ConfigureDesignRules(Board : IPCB_Board);
Var
    Rule    : IPCB_Rule;
    IsNew   : Boolean;
    HcScope : String;
    LgScope : String;
Begin
    HcScope := 'InNet(''12V_RAW'') Or InNet(''12V_IN'') Or InNet(''6V_RAW'') Or InNet(''6V_SERVO'')';
    LgScope := 'InNet(''+5V'') Or InNet(''+3V3'')';

    { 1. Width_Power_HighCurrent }
    Rule := FindRuleByName(Board, 'Width_Power_HighCurrent');
    IsNew := (Rule = Nil);
    If IsNew Then Begin Rule := PCBServer.PCBRuleFactory(eRule_MaxMinWidth); Rule.Name := 'Width_Power_HighCurrent'; End;
    Rule.Enabled                    := True;
    Rule.Scope1Expression           := HcScope;
    Rule.MinWidth[eTopLayer]        := MMsToCoord(W_HC_MIN_MM);
    Rule.FavoredWidth[eTopLayer]    := MMsToCoord(W_HC_FAV_MM);
    Rule.MaxWidth[eTopLayer]        := MMsToCoord(W_HC_MAX_MM);
    Rule.MinWidth[eBottomLayer]     := MMsToCoord(W_HC_MIN_MM);
    Rule.FavoredWidth[eBottomLayer] := MMsToCoord(W_HC_FAV_MM);
    Rule.MaxWidth[eBottomLayer]     := MMsToCoord(W_HC_MAX_MM);
    If IsNew Then Board.AddPCBObject(Rule);

    { 2. Width_Power_GND }
    Rule := FindRuleByName(Board, 'Width_Power_GND');
    IsNew := (Rule = Nil);
    If IsNew Then Begin Rule := PCBServer.PCBRuleFactory(eRule_MaxMinWidth); Rule.Name := 'Width_Power_GND'; End;
    Rule.Enabled                    := True;
    Rule.Scope1Expression           := 'InNet(''GND'')';
    Rule.MinWidth[eTopLayer]        := MMsToCoord(W_GND_MIN_MM);
    Rule.FavoredWidth[eTopLayer]    := MMsToCoord(W_GND_FAV_MM);
    Rule.MaxWidth[eTopLayer]        := MMsToCoord(W_GND_MAX_MM);
    Rule.MinWidth[eBottomLayer]     := MMsToCoord(W_GND_MIN_MM);
    Rule.FavoredWidth[eBottomLayer] := MMsToCoord(W_GND_FAV_MM);
    Rule.MaxWidth[eBottomLayer]     := MMsToCoord(W_GND_MAX_MM);
    If IsNew Then Board.AddPCBObject(Rule);

    { 3. Width_Power_Logic }
    Rule := FindRuleByName(Board, 'Width_Power_Logic');
    IsNew := (Rule = Nil);
    If IsNew Then Begin Rule := PCBServer.PCBRuleFactory(eRule_MaxMinWidth); Rule.Name := 'Width_Power_Logic'; End;
    Rule.Enabled                    := True;
    Rule.Scope1Expression           := LgScope;
    Rule.MinWidth[eTopLayer]        := MMsToCoord(W_LOGIC_MIN_MM);
    Rule.FavoredWidth[eTopLayer]    := MMsToCoord(W_LOGIC_FAV_MM);
    Rule.MaxWidth[eTopLayer]        := MMsToCoord(W_LOGIC_MAX_MM);
    Rule.MinWidth[eBottomLayer]     := MMsToCoord(W_LOGIC_MIN_MM);
    Rule.FavoredWidth[eBottomLayer] := MMsToCoord(W_LOGIC_FAV_MM);
    Rule.MaxWidth[eBottomLayer]     := MMsToCoord(W_LOGIC_MAX_MM);
    If IsNew Then Board.AddPCBObject(Rule);

    { 4. Width default }
    Rule := FindRuleByName(Board, 'Width');
    IsNew := (Rule = Nil);
    If IsNew Then Begin Rule := PCBServer.PCBRuleFactory(eRule_MaxMinWidth); Rule.Name := 'Width'; End;
    Rule.Enabled                    := True;
    Rule.Scope1Expression           := 'All';
    Rule.MinWidth[eTopLayer]        := MMsToCoord(W_SIG_MIN_MM);
    Rule.FavoredWidth[eTopLayer]    := MMsToCoord(W_SIG_FAV_MM);
    Rule.MaxWidth[eTopLayer]        := MMsToCoord(W_SIG_MAX_MM);
    Rule.MinWidth[eBottomLayer]     := MMsToCoord(W_SIG_MIN_MM);
    Rule.FavoredWidth[eBottomLayer] := MMsToCoord(W_SIG_FAV_MM);
    Rule.MaxWidth[eBottomLayer]     := MMsToCoord(W_SIG_MAX_MM);
    If IsNew Then Board.AddPCBObject(Rule);

    { 5. Clearance_HighCurrent_Domain }
    Rule := FindRuleByName(Board, 'Clearance_HighCurrent_Domain');
    IsNew := (Rule = Nil);
    If IsNew Then Begin Rule := PCBServer.PCBRuleFactory(eRule_Clearance); Rule.Name := 'Clearance_HighCurrent_Domain'; End;
    Rule.Enabled          := True;
    Rule.Scope1Expression := HcScope;
    Rule.Scope2Expression := 'All';
    Rule.NetScope         := eNetScope_DifferentNetsOnly;
    Rule.Gap              := MMsToCoord(CLR_HC_MM);
    If IsNew Then Board.AddPCBObject(Rule);

    { 6. Clearance default }
    Rule := FindRuleByName(Board, 'Clearance');
    IsNew := (Rule = Nil);
    If IsNew Then Begin Rule := PCBServer.PCBRuleFactory(eRule_Clearance); Rule.Name := 'Clearance'; End;
    Rule.Enabled          := True;
    Rule.Scope1Expression := 'All';
    Rule.Scope2Expression := 'All';
    Rule.NetScope         := eNetScope_DifferentNetsOnly;
    Rule.Gap              := MMsToCoord(CLR_GEN_MM);
    If IsNew Then Board.AddPCBObject(Rule);

    { 7. RoutingVias (0.40 mm drill / 0.80 mm pad) }
    Rule := FindRuleByName(Board, 'RoutingVias');
    IsNew := (Rule = Nil);
    If IsNew Then Begin Rule := PCBServer.PCBRuleFactory(eRule_RoutingViaStyle); Rule.Name := 'RoutingVias'; End;
    Rule.Enabled           := True;
    Rule.Scope1Expression  := 'All';
    Rule.MinWidth          := MMsToCoord(VIA_PAD_MIN_MM);
    Rule.MaxWidth          := MMsToCoord(VIA_PAD_MAX_MM);
    Rule.PreferedWidth     := MMsToCoord(VIA_PAD_MM);
    Rule.MinHoleWidth      := MMsToCoord(VIA_HOLE_MIN_MM);
    Rule.MaxHoleWidth      := MMsToCoord(VIA_HOLE_MAX_MM);
    Rule.PreferedHoleWidth := MMsToCoord(VIA_HOLE_MM);
    If IsNew Then Board.AddPCBObject(Rule);

    { 8. HoleSize (0.30..3.50 mm accommodating 3.20 mm M3 NPTH mounting holes) }
    Rule := FindRuleByName(Board, 'HoleSize');
    IsNew := (Rule = Nil);
    If IsNew Then Begin Rule := PCBServer.PCBRuleFactory(eRule_MaxMinHoleSize); Rule.Name := 'HoleSize'; End;
    Rule.Enabled          := True;
    Rule.Scope1Expression := 'All';
    Rule.MinLimit         := MMsToCoord(HOLE_MIN_MM);
    Rule.MaxLimit         := MMsToCoord(HOLE_MAX_MM);
    If IsNew Then Board.AddPCBObject(Rule);

    { 9. HoleToHoleClearance (0.50 mm) }
    Rule := FindRuleByName(Board, 'HoleToHoleClearance');
    IsNew := (Rule = Nil);
    If IsNew Then Begin Rule := PCBServer.PCBRuleFactory(eRule_HoleToHoleClearance); Rule.Name := 'HoleToHoleClearance'; End;
    Rule.Enabled          := True;
    Rule.Scope1Expression := 'All';
    Rule.Gap              := MMsToCoord(HOLE_TO_HOLE_MM);
    If IsNew Then Board.AddPCBObject(Rule);

    { 10. BoardOutlineClearance_JLCPCB (0.50 mm enforced by POLY_INSET_MM + Keep-Out boundary) }
    Rule := FindRuleByName(Board, 'BoardOutlineClearance_JLCPCB');
    IsNew := (Rule = Nil);
    If IsNew Then Begin Rule := PCBServer.PCBRuleFactory(eRule_BoardOutlineClearance); Rule.Name := 'BoardOutlineClearance_JLCPCB'; End;
    Rule.Enabled          := True;
    Rule.Scope1Expression := 'All';
    If IsNew Then Board.AddPCBObject(Rule);

    { 11. PolygonConnect (4 spokes, 90 deg, 0.60 mm spoke, 0.30 mm gap) }
    Rule := FindRuleByName(Board, 'PolygonConnect');
    IsNew := (Rule = Nil);
    If IsNew Then Begin Rule := PCBServer.PCBRuleFactory(eRule_PolygonConnectStyle); Rule.Name := 'PolygonConnect'; End;
    Rule.Enabled              := True;
    Rule.Scope1Expression     := 'All';
    Rule.ConnectStyle         := eReliefConnectToPlane;
    Rule.ReliefConductorWidth := MMsToCoord(POLY_SPOKE_W_MM);
    Rule.ReliefAirGap         := MMsToCoord(POLY_AIR_GAP_MM);
    Rule.ReliefEntries        := 4;
    If IsNew Then Board.AddPCBObject(Rule);

    { 12. MinimumSolderMaskSliver (0.10 mm) }
    Rule := FindRuleByName(Board, 'MinimumSolderMaskSliver');
    IsNew := (Rule = Nil);
    If IsNew Then Begin Rule := PCBServer.PCBRuleFactory(eRule_MinimumSolderMaskSliver); Rule.Name := 'MinimumSolderMaskSliver'; End;
    Rule.Enabled             := True;
    Rule.Scope1Expression    := 'All';
    Rule.MinSolderMaskSliver := MMsToCoord(MASK_SLIVER_MM);
    If IsNew Then Board.AddPCBObject(Rule);

    { 13. SilkToSilkClearance (0.15 mm) }
    Rule := FindRuleByName(Board, 'SilkToSilkClearance');
    IsNew := (Rule = Nil);
    If IsNew Then Begin Rule := PCBServer.PCBRuleFactory(eRule_SilkToSilkClearance); Rule.Name := 'SilkToSilkClearance'; End;
    Rule.Enabled             := True;
    Rule.Scope1Expression    := 'All';
    Rule.SilkToSilkClearance := MMsToCoord(SILK_TO_SILK_MM);
    If IsNew Then Board.AddPCBObject(Rule);

    { 14. Disable SilkToSolderMaskClearance (library footprints + JLCPCB CAM clipping) }
    DisableRulesByKind(Board, eRule_SilkToSolderMaskClearance);

    { 15. ComponentClearance (0.25 mm) }
    Rule := FindRuleByName(Board, 'ComponentClearance');
    IsNew := (Rule = Nil);
    If IsNew Then Begin Rule := PCBServer.PCBRuleFactory(eRule_ComponentClearance); Rule.Name := 'ComponentClearance'; End;
    Rule.Enabled          := True;
    Rule.Scope1Expression := 'All';
    Rule.Gap              := MMsToCoord(COMP_CLR_MM);
    If IsNew Then Board.AddPCBObject(Rule);
End;

Procedure RouteAll20Nets(Board : IPCB_Board);
Var
    Net12VRaw, Net12VIn, Net6VRaw, Net6VServo : IPCB_Net;
    Net5V, Net3V3, NetGnd                     : IPCB_Net;
    NetPwmYawMcu, NetPwmYaw                   : IPCB_Net;
    NetPwmPitMcu, NetPwmPit                   : IPCB_Net;
    NetVisTx, NetVisRx, NetTelTx, NetTelRx    : IPCB_Net;
    NetI2cScl, NetI2cSda                      : IPCB_Net;
    NetLedFault, NetLed1A, NetLed3A           : IPCB_Net;
Begin
    Net12VRaw    := FindNetByName(Board, '12V_RAW');
    Net12VIn     := FindNetByName(Board, '12V_IN');
    Net6VRaw     := FindNetByName(Board, '6V_RAW');
    Net6VServo   := FindNetByName(Board, '6V_SERVO');
    Net5V        := FindNetByName(Board, '+5V');
    Net3V3       := FindNetByName(Board, '+3V3');
    NetGnd       := FindNetByName(Board, 'GND');
    NetPwmYawMcu := FindNetByName(Board, 'PWM_YAW_MCU');
    NetPwmYaw    := FindNetByName(Board, 'PWM_YAW');
    NetPwmPitMcu := FindNetByName(Board, 'PWM_PITCH_MCU');
    NetPwmPit    := FindNetByName(Board, 'PWM_PITCH');
    NetVisTx     := FindNetByName(Board, 'VIS_UART1_TX');
    NetVisRx     := FindNetByName(Board, 'VIS_UART1_RX');
    NetTelTx     := FindNetByName(Board, 'TEL_UART2_TX');
    NetTelRx     := FindNetByName(Board, 'TEL_UART2_RX');
    NetI2cScl    := FindNetByName(Board, 'I2C1_SCL');
    NetI2cSda    := FindNetByName(Board, 'I2C1_SDA');
    NetLedFault  := FindNetByName(Board, 'LED_FAULT');
    NetLed1A     := FindNetByName(Board, 'NetLED1_A');
    NetLed3A     := FindNetByName(Board, 'NetLED3_A');

    { 1. 12V_RAW (2.50 mm TopLayer: J1-1 -> D1-A) }
    AddTrack(Board, eTopLayer, Net12VRaw,  5.50, 19.00,  5.50, 24.50, 2.50);

    { 2. 12V_IN (2.50 mm TopLayer: D1-K -> U2-1; 0.80 mm taps to C3-1, R9-1) }
    AddTrack(Board, eTopLayer, Net12VIn,   5.50, 28.50,  5.50, 31.20, 2.50);
    AddTrack(Board, eTopLayer, Net12VIn,   5.50, 31.20,  8.80, 31.20, 2.50);
    AddTrack(Board, eTopLayer, Net12VIn,   8.80, 31.20,  8.80, 23.70, 2.50);
    AddTrack(Board, eTopLayer, Net12VIn,   8.80, 23.70, 12.60, 23.70, 2.50);
    AddTrack(Board, eTopLayer, Net12VIn,   8.80, 27.30, 11.00, 27.30, 0.80);
    AddTrack(Board, eTopLayer, Net12VIn,   8.80, 31.20, 17.00, 31.20, 0.80);
    AddTrack(Board, eTopLayer, Net12VIn,  17.00, 31.20, 17.00, 27.30, 0.80);

    { 3. 6V_RAW (2.50 mm BottomLayer: U2-3 -> U4-6 via THT barrels, 1.70 mm centered stub at U4-6; TopLayer 0.80 mm tap C4-1) }
    AddTrack(Board, eBottomLayer, Net6VRaw, 62.10, 23.70, 62.10, 33.50, 2.50);
    AddTrack(Board, eBottomLayer, Net6VRaw, 62.10, 33.50, 46.50, 33.50, 2.50);
    AddTrack(Board, eBottomLayer, Net6VRaw, 46.50, 33.50, 46.50, 45.20, 2.50);
    AddTrack(Board, eBottomLayer, Net6VRaw, 46.50, 45.20, 46.50, 48.00, 1.70);
    AddTrack(Board, eTopLayer,    Net6VRaw, 62.10, 23.70, 65.00, 23.70, 0.80);
    AddTrack(Board, eTopLayer,    Net6VRaw, 65.00, 23.70, 66.15, 22.50, 0.80);

    { 4. 6V_SERVO (TopLayer 1.70 mm stub U4-5 -> 2.50 mm trunk -> C1-1; 3-via array -> BottomLayer 2.50 mm -> J2-2 & J3-2; 0.80 mm taps C12/C13/C5/C6) }
    AddTrack(Board, eTopLayer,    Net6VServo, 49.04, 48.00, 49.04, 45.20, 1.70);
    AddTrack(Board, eTopLayer,    Net6VServo, 49.04, 45.20, 49.04, 27.80, 2.50);
    AddTrack(Board, eTopLayer,    Net6VServo, 49.04, 27.80, 70.00, 27.80, 2.50);
    AddTrack(Board, eTopLayer,    Net6VServo, 70.00, 27.80, 70.00, 10.00, 2.50);
    { 3 parallel 0.40/0.80 mm vias + C1-1 THT barrel along X=70.00 for Top->Bottom 5A transition }
    AddStdVia(Board, Net6VServo, 70.00, 14.20);
    AddStdVia(Board, Net6VServo, 70.00, 15.50);
    AddStdVia(Board, Net6VServo, 70.00, 16.80);
    AddTrack(Board, eBottomLayer, Net6VServo, 70.00, 16.80, 70.00,  7.20, 2.50);
    AddTrack(Board, eBottomLayer, Net6VServo, 70.00,  7.20, 81.80,  7.20, 2.50);
    AddTrack(Board, eBottomLayer, Net6VServo, 81.80,  7.20, 81.80,  8.54, 2.50);
    AddTrack(Board, eBottomLayer, Net6VServo, 81.80,  8.54, 88.00,  8.54, 2.50);
    AddTrack(Board, eBottomLayer, Net6VServo, 88.00,  8.54, 91.80,  8.54, 2.50);
    AddTrack(Board, eBottomLayer, Net6VServo, 91.80,  8.54, 91.80, 14.04, 2.50);
    AddTrack(Board, eBottomLayer, Net6VServo, 91.80, 14.04, 95.50, 14.04, 2.50);
    { Short 0.80 mm TopLayer decoupling taps via local vias into BottomLayer 6V_SERVO }
    AddStdVia(Board, Net6VServo, 80.50,  8.54);
    AddTrack(Board, eTopLayer,    Net6VServo, 80.50,  8.54, 80.50, 12.00, 0.80);
    AddStdVia(Board, Net6VServo, 83.50,  8.54);
    AddTrack(Board, eTopLayer,    Net6VServo, 83.50,  8.54, 83.50,  7.00, 0.80);
    AddTrack(Board, eTopLayer,    Net6VServo, 83.50,  8.54, 84.50,  9.54, 0.80);
    AddTrack(Board, eTopLayer,    Net6VServo, 84.50,  9.54, 84.50, 12.00, 0.80);
    AddStdVia(Board, Net6VServo, 91.80, 14.50);

    { 7. GND explicit 2.50 mm High-Current Power Return Trunk (J1-2 <-> U2-2 <-> U2-4 <-> C1-2 <-> J2-3 <-> J3-3) }
    AddTrack(Board, eTopLayer,    NetGnd,  5.50, 13.92,  5.50, 10.50, 2.50);
    AddTrack(Board, eTopLayer,    NetGnd,  5.50, 10.50, 12.60, 10.50, 2.50);
    AddTrack(Board, eTopLayer,    NetGnd, 12.60, 10.50, 12.60,  3.30, 2.50);
    AddTrack(Board, eTopLayer,    NetGnd, 12.60,  3.30, 62.10,  3.30, 2.50);
    AddTrack(Board, eTopLayer,    NetGnd, 62.10,  3.30, 75.00,  3.30, 2.50);
    AddTrack(Board, eTopLayer,    NetGnd, 75.00,  3.30, 75.00, 10.00, 2.50);
    AddTrack(Board, eTopLayer,    NetGnd, 75.00, 10.00, 75.00, 17.50, 2.50);
    AddTrack(Board, eTopLayer,    NetGnd, 75.00, 17.50, 95.50, 17.50, 2.50);
    AddTrack(Board, eTopLayer,    NetGnd, 88.00, 17.50, 88.00, 11.08, 2.50);
    AddTrack(Board, eTopLayer,    NetGnd, 95.50, 17.50, 95.50, 16.58, 2.50);

    { 5. +5V Logic Power Rail (0.80 mm TopLayer: U1_R-1 -> top corridor Y=87.6 -> J4-5 & C8-1) }
    AddTrack(Board, eTopLayer, Net5V, 88.68, 83.20, 88.68, 87.60, 0.80);
    AddTrack(Board, eTopLayer, Net5V, 88.68, 87.60, 51.00, 87.60, 0.80);
    AddTrack(Board, eTopLayer, Net5V, 51.00, 87.60, 51.00, 76.50, 0.80);
    AddTrack(Board, eTopLayer, Net5V, 51.00, 76.50, 47.20, 76.50, 0.80);
    AddTrack(Board, eTopLayer, Net5V, 47.20, 76.50, 47.20, 71.00, 0.80);
    AddTrack(Board, eTopLayer, Net5V, 47.20, 71.00, 50.50, 71.00, 0.80);
    AddTrack(Board, eTopLayer, Net5V, 50.50, 71.00, 53.00, 71.00, 0.80);
    AddTrack(Board, eTopLayer, Net5V, 53.00, 71.00, 55.00, 71.84, 0.80);

    { 6. +3V3 Logic Power Rail (0.80 mm trunk, 0.60 mm taps: U1_L-1 -> C9-1 -> BottomLayer X=58.00 -> U4-1, via -> TopLayer C11-1, R5-1, R6-1) }
    AddTrack(Board, eTopLayer,    Net3V3, 70.90, 83.20, 68.50, 84.20, 0.80);
    AddTrack(Board, eTopLayer,    Net3V3, 68.50, 84.20, 66.40, 84.20, 0.80);
    AddTrack(Board, eBottomLayer, Net3V3, 70.90, 83.20, 58.00, 83.20, 0.80);
    AddTrack(Board, eBottomLayer, Net3V3, 58.00, 83.20, 58.00, 54.80, 0.80);
    AddTrack(Board, eBottomLayer, Net3V3, 58.00, 54.80, 59.20, 54.80, 0.80);
    AddTrack(Board, eBottomLayer, Net3V3, 59.20, 54.80, 59.20, 48.00, 0.80);
    AddStdVia(Board, Net3V3, 58.00, 54.80);
    AddTrack(Board, eTopLayer,    Net3V3, 58.00, 54.80, 58.20, 54.80, 0.60);
    AddTrack(Board, eTopLayer,    Net3V3, 58.20, 54.80, 58.20, 52.30, 0.60);
    AddTrack(Board, eTopLayer,    Net3V3, 58.00, 54.80, 52.50, 54.80, 0.60);
    AddTrack(Board, eTopLayer,    Net3V3, 52.50, 54.80, 52.50, 52.30, 0.60);
    AddTrack(Board, eTopLayer,    Net3V3, 52.50, 54.80, 47.00, 54.80, 0.60);
    AddTrack(Board, eTopLayer,    Net3V3, 47.00, 54.80, 47.00, 52.30, 0.60);

    { 8. PWM_YAW_MCU (0.30 mm TopLayer: U1_R-14 PA0 -> R1-1) }
    AddTrack(Board, eTopLayer, NetPwmYawMcu, 88.68, 50.18, 93.00, 50.18, 0.30);
    AddTrack(Board, eTopLayer, NetPwmYawMcu, 93.00, 50.18, 93.00, 50.50, 0.30);
    AddTrack(Board, eTopLayer, NetPwmYawMcu, 93.00, 50.50, 95.50, 50.50, 0.30);

    { 9. PWM_YAW (0.30 mm: R1-2 -> TopLayer -> BottomLayer hop under Y=17.50 GND -> TopLayer X=86.00 lane -> J2-1) }
    AddTrack(Board, eTopLayer,    NetPwmYaw, 95.50, 48.50, 92.50, 48.50, 0.30);
    AddTrack(Board, eTopLayer,    NetPwmYaw, 92.50, 48.50, 92.50, 20.50, 0.30);
    AddTrack(Board, eTopLayer,    NetPwmYaw, 92.50, 20.50, 86.00, 20.50, 0.30);
    AddStdVia(Board, NetPwmYaw, 86.00, 20.50);
    AddTrack(Board, eBottomLayer, NetPwmYaw, 86.00, 20.50, 86.00, 15.00, 0.30);
    AddStdVia(Board, NetPwmYaw, 86.00, 15.00);
    AddTrack(Board, eTopLayer,    NetPwmYaw, 86.00, 15.00, 86.00,  6.00, 0.30);
    AddTrack(Board, eTopLayer,    NetPwmYaw, 86.00,  6.00, 88.00,  6.00, 0.30);

    { 10. PWM_PITCH_MCU (0.30 mm: U1_R-13 PA1 -> BottomLayer -> via -> TopLayer -> R2-1) }
    AddTrack(Board, eBottomLayer, NetPwmPitMcu, 88.68, 52.72, 93.40, 52.72, 0.30);
    AddTrack(Board, eBottomLayer, NetPwmPitMcu, 93.40, 52.72, 93.40, 45.50, 0.30);
    AddStdVia(Board, NetPwmPitMcu, 93.40, 45.50);
    AddTrack(Board, eTopLayer,    NetPwmPitMcu, 93.40, 45.50, 95.50, 45.50, 0.30);

    { 11. PWM_PITCH (0.30 mm TopLayer: R2-2 -> X=97.80 right corridor -> J3-1, 3W clear of PWM_YAW) }
    AddTrack(Board, eTopLayer, NetPwmPit, 95.50, 43.50, 97.80, 43.50, 0.30);
    AddTrack(Board, eTopLayer, NetPwmPit, 97.80, 43.50, 97.80, 11.50, 0.30);
    AddTrack(Board, eTopLayer, NetPwmPit, 97.80, 11.50, 95.50, 11.50, 0.30);

    { 12. VIS_UART1_TX (0.30 mm TopLayer: U1_L-16 PB6 -> J4-2) }
    AddTrack(Board, eTopLayer, NetVisTx, 70.90, 45.10, 64.50, 45.10, 0.30);
    AddTrack(Board, eTopLayer, NetVisTx, 64.50, 45.10, 64.50, 79.46, 0.30);
    AddTrack(Board, eTopLayer, NetVisTx, 64.50, 79.46, 55.00, 79.46, 0.30);

    { 13. VIS_UART1_RX (0.30 mm TopLayer: U1_L-17 PB7 -> J4-3, >=0.90 mm 3W clear of TX) }
    AddTrack(Board, eTopLayer, NetVisRx, 70.90, 42.56, 63.40, 42.56, 0.30);
    AddTrack(Board, eTopLayer, NetVisRx, 63.40, 42.56, 63.40, 76.92, 0.30);
    AddTrack(Board, eTopLayer, NetVisRx, 63.40, 76.92, 55.00, 76.92, 0.30);

    { 14. TEL_UART2_RX (0.30 mm TopLayer: U1_R-11 PA3 -> J6-2) }
    AddTrack(Board, eTopLayer, NetTelRx, 88.68, 57.80, 92.20, 57.80, 0.30);
    AddTrack(Board, eTopLayer, NetTelRx, 92.20, 57.80, 92.20, 59.46, 0.30);
    AddTrack(Board, eTopLayer, NetTelRx, 92.20, 59.46, 95.50, 59.46, 0.30);

    { 15. TEL_UART2_TX (0.30 mm TopLayer: U1_R-12 PA2 -> J6-3, 3W clear of RX) }
    AddTrack(Board, eTopLayer, NetTelTx, 88.68, 55.26, 92.20, 55.26, 0.30);
    AddTrack(Board, eTopLayer, NetTelTx, 92.20, 55.26, 92.20, 56.92, 0.30);
    AddTrack(Board, eTopLayer, NetTelTx, 92.20, 56.92, 95.50, 56.92, 0.30);

    { 16. I2C1_SCL (0.30 mm: U1_L-18 PB8 -> BottomLayer -> U4-3; TopLayer U4-3 -> R5-2) }
    AddTrack(Board, eBottomLayer, NetI2cScl, 70.90, 40.02, 54.12, 40.02, 0.30);
    AddTrack(Board, eBottomLayer, NetI2cScl, 54.12, 40.02, 54.12, 48.00, 0.30);
    AddTrack(Board, eTopLayer,    NetI2cScl, 54.12, 48.00, 54.50, 49.50, 0.30);
    AddTrack(Board, eTopLayer,    NetI2cScl, 54.50, 49.50, 54.50, 52.30, 0.30);

    { 17. I2C1_SDA (0.30 mm: U1_L-19 PB9 -> BottomLayer -> U4-4; TopLayer U4-4 -> R6-2, >=2.54 mm 3W+ from SCL) }
    AddTrack(Board, eBottomLayer, NetI2cSda, 70.90, 37.48, 51.58, 37.48, 0.30);
    AddTrack(Board, eBottomLayer, NetI2cSda, 51.58, 37.48, 51.58, 48.00, 0.30);
    AddTrack(Board, eTopLayer,    NetI2cSda, 51.58, 48.00, 49.00, 49.80, 0.30);
    AddTrack(Board, eTopLayer,    NetI2cSda, 49.00, 49.80, 49.00, 52.30, 0.30);

    { 18. LED_FAULT (0.30 mm: U1_L-3 PB12 -> BottomLayer X=61.00 -> via -> TopLayer -> R4-1, clear of +3V3 X=58.00) }
    AddTrack(Board, eBottomLayer, NetLedFault, 70.90, 78.12, 61.00, 78.12, 0.30);
    AddTrack(Board, eBottomLayer, NetLedFault, 61.00, 78.12, 61.00, 62.00, 0.30);
    AddStdVia(Board, NetLedFault, 61.00, 62.00);
    AddTrack(Board, eTopLayer,    NetLedFault, 61.00, 62.00, 49.00, 62.00, 0.30);

    { 19. NetLED1_A (0.30 mm TopLayer: R9-2 -> LED1-A) }
    AddTrack(Board, eTopLayer, NetLed1A, 19.00, 27.30, 23.50, 27.30, 0.30);

    { 20. NetLED3_A (0.30 mm TopLayer: R4-2 -> LED3-A) }
    AddTrack(Board, eTopLayer, NetLed3A, 47.00, 62.00, 42.00, 62.00, 0.30);
End;

Procedure PlaceGNDStitchingVias(Board : IPCB_Board);
Var
    NetGnd : IPCB_Net;
Begin
    NetGnd := FindNetByName(Board, 'GND');

    { Decoupling cap GND return vias (adjacent to SMD GND pads, clear of BottomLayer 6V_SERVO) }
    AddStdVia(Board, NetGnd, 14.50, 27.30);  { C3-2 }
    AddStdVia(Board, NetGnd, 66.15, 18.80);  { C4-2 }
    AddStdVia(Board, NetGnd, 80.50, 15.60);  { C12-2 }
    AddStdVia(Board, NetGnd, 83.50,  3.50);  { C13-2 }
    AddStdVia(Board, NetGnd, 84.50, 15.60);  { C5-2 }
    AddStdVia(Board, NetGnd, 93.80, 17.50);  { C6-2 / J3-3 }
    AddStdVia(Board, NetGnd, 50.50, 74.80);  { C8-2 }
    AddStdVia(Board, NetGnd, 66.40, 80.50);  { C9-2 }
    AddStdVia(Board, NetGnd, 61.80, 52.30);  { C11-2 }

    { Power return & domain boundary stitching vias }
    AddStdVia(Board, NetGnd, 25.00,  3.30);
    AddStdVia(Board, NetGnd, 40.00,  3.30);
    AddStdVia(Board, NetGnd, 55.00,  3.30);
    AddStdVia(Board, NetGnd, 25.00, 33.50);
    AddStdVia(Board, NetGnd, 38.00, 33.50);
    AddStdVia(Board, NetGnd, 75.00, 17.50);

    { MCU interior & board perimeter stitching vias (all clear of M3 Keep-Out rings) }
    AddStdVia(Board, NetGnd, 76.00, 75.00);
    AddStdVia(Board, NetGnd, 83.00, 75.00);
    AddStdVia(Board, NetGnd, 76.00, 55.00);
    AddStdVia(Board, NetGnd, 83.00, 55.00);
    AddStdVia(Board, NetGnd, 15.00, 85.50);
    AddStdVia(Board, NetGnd, 35.00, 85.50);
    AddStdVia(Board, NetGnd, 15.00, 55.00);
    AddStdVia(Board, NetGnd, 30.00, 55.00);
End;

Procedure AddGNDPour(Board : IPCB_Board; Layer : TLayer; PolyName : String; NetGnd : IPCB_Net);
Var
    Poly : IPCB_Polygon;
    Seg  : TPolySegment;
Begin
    Poly := PCBServer.PCBObjectFactory(ePolyObject, eNoDimension, eCreate_Default);
    Poly.Name                := PolyName;
    Poly.Layer               := Layer;
    Poly.Net                 := NetGnd;
    Poly.PolyHatchStyle      := ePolySolid;
    Poly.PourOver            := ePolygonPourOver_SameNet;
    Poly.RemoveDead          := True;
    Poly.RemoveIslandsByArea := True;
    Poly.ArcApproximation    := MMsToCoord(0.05);

    Poly.PointCount := 4;
    Seg := Board.BoardOutline.Segments[0];
    Seg.Kind := ePolySegmentLine;

    Seg.vx := MMsToCoord(BOARD_OX_MM + POLY_INSET_MM);
    Seg.vy := MMsToCoord(BOARD_OY_MM + POLY_INSET_MM);
    Poly.Segments[0] := Seg;

    Seg.vx := MMsToCoord(BOARD_OX_MM + BOARD_W_MM - POLY_INSET_MM);
    Seg.vy := MMsToCoord(BOARD_OY_MM + POLY_INSET_MM);
    Poly.Segments[1] := Seg;

    Seg.vx := MMsToCoord(BOARD_OX_MM + BOARD_W_MM - POLY_INSET_MM);
    Seg.vy := MMsToCoord(BOARD_OY_MM + BOARD_H_MM - POLY_INSET_MM);
    Poly.Segments[2] := Seg;

    Seg.vx := MMsToCoord(BOARD_OX_MM + POLY_INSET_MM);
    Seg.vy := MMsToCoord(BOARD_OY_MM + BOARD_H_MM - POLY_INSET_MM);
    Poly.Segments[3] := Seg;

    Board.AddPCBObject(Poly);
    Poly.Rebuild;
End;

Procedure CreateDualLayerGNDPours(Board : IPCB_Board);
Var
    NetGnd : IPCB_Net;
Begin
    NetGnd := FindNetByName(Board, 'GND');
    If NetGnd = Nil Then
    Begin
        ShowError('GND net not found on AURORA_Carrier.PcbDoc.');
        Exit;
    End;

    AddGNDPour(Board, eTopLayer,    'GND_Top',    NetGnd);
    AddGNDPour(Board, eBottomLayer, 'GND_Bottom', NetGnd);
End;

Procedure RunAURORAAutoLayoutAndRoute;
Var
    Board : IPCB_Board;
Begin
    If PCBServer = Nil Then
    Begin
        ShowError('PCB Server is not available.');
        Exit;
    End;

    Board := PCBServer.GetCurrentPCBBoard;
    If Board = Nil Then
    Begin
        ShowError('No active PCB document found. Please open and focus AURORA_Carrier.PcbDoc first.');
        Exit;
    End;

    PCBServer.PreProcess;
    Try
        CleanPreviousScriptObjects(Board);
        SetBoardOutlineAndKeepOut(Board);
        PlaceCornerM3MountingHoles(Board);
        PlaceAll28Components(Board);
        CreateNetClasses(Board);
        ConfigureDesignRules(Board);
        RouteAll20Nets(Board);
        PlaceGNDStitchingVias(Board);
        CreateDualLayerGNDPours(Board);

        Board.ViewManager_FullUpdate;
    Finally
        PCBServer.PostProcess;
    End;

    Client.SendMessage('PCB:Zoom', 'Action=All', 255, Client.CurrentView);
    ShowMessage('Project AURORA v2.3 Auto-Layout, Auto-Route, M3 Holes, JLCPCB Rules, and Dual-Layer GND Pour completed! Press T->G->A to verify pours, T->D for DRC, and Ctrl+S to save.');
End;
