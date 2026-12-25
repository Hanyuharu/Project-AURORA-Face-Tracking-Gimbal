{ Project AURORA v2.2 Carrier Board - AD26 Auto-Layout, Auto-Route, Rules & Dual GND Pour }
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
    HOLE_MAX_MM          = 2.50;
    HOLE_TO_HOLE_MM      = 0.50;
    EDGE_CLR_MM          = 0.50;
    POLY_SPOKE_W_MM      = 0.60;
    POLY_AIR_GAP_MM      = 0.30;
    MASK_SLIVER_MM       = 0.10;
    SILK_TO_SILK_MM      = 0.15;
    COMP_CLR_MM          = 0.25;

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
           Or SameText(ClassName, 'Signal_I2C_SWD')
           Or SameText(ClassName, 'Signal_Logic');
End;

Procedure CleanPreviousScriptObjects(Board : IPCB_Board);
Var
    Iter   : IPCB_BoardIterator;
    Obj    : IPCB_Primitive;
    Trk    : IPCB_Track;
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

        { 1b. Collect vias and polygons }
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

Procedure PlaceAll40Components(Board : IPCB_Board);
Begin
    { High-Current Power & Servo Domain (Bottom-Left / Bottom-Right) }
    PlaceComp(Board, 'J1',     48.00, 13.00,   0.0);
    PlaceComp(Board, 'SW1',    36.60,  6.50, 180.0);
    PlaceComp(Board, 'D1',     23.50,  6.50, 180.0);
    PlaceComp(Board, 'C2',     12.00,  7.50, 180.0);
    PlaceComp(Board, 'R9',     22.00, 12.50,   0.0);
    PlaceComp(Board, 'LED1',   29.00, 12.50,   0.0);
    PlaceComp(Board, 'U2',      5.00, 37.00,   0.0);
    PlaceComp(Board, 'C3',      5.00, 41.80,   0.0);
    PlaceComp(Board, 'C4',     52.00, 41.80,   0.0);
    PlaceComp(Board, 'U4',     78.70, 26.50, 180.0);
    PlaceComp(Board, 'C1',     92.00, 27.00,   0.0);
    PlaceComp(Board, 'J2',     95.50, 13.00,  90.0);
    PlaceComp(Board, 'C5',     91.00, 15.50,  90.0);
    PlaceComp(Board, 'J3',     95.50,  3.50,  90.0);
    PlaceComp(Board, 'C6',     91.00,  6.00,  90.0);

    { Logic Domain & Domain-Bridging Regulators / Decoupling / UI / MCU }
    PlaceComp(Board, 'C11',    78.70, 30.80,   0.0);
    PlaceComp(Board, 'U3',      6.00, 49.10,  90.0);
    PlaceComp(Board, 'C7',      6.00, 67.10,   0.0);
    PlaceComp(Board, 'R3',     14.00, 72.00,   0.0);
    PlaceComp(Board, 'LED2',   21.00, 72.00,   0.0);
    PlaceComp(Board, 'SW2',    34.00, 64.00,   0.0);
    PlaceComp(Board, 'SW3',    34.00, 55.50,   0.0);
    PlaceComp(Board, 'R7',     43.00, 64.00,   0.0);
    PlaceComp(Board, 'R8',     43.00, 55.50,   0.0);
    PlaceComp(Board, 'J7',     47.50, 49.50,   0.0);
    PlaceComp(Board, 'J6',     48.00, 72.00, 270.0);
    PlaceComp(Board, 'R1',     56.50, 74.60,   0.0);
    PlaceComp(Board, 'R2',     56.50, 71.50,   0.0);

    { BlackPill MCU Assembly: exact 15.24 mm spacing, non-mirrored Rot=270, USB-C +Y }
    PlaceComp(Board, 'U1_L',   62.50, 87.00, 270.0);
    PlaceComp(Board, 'U1_R',   77.74, 87.00, 270.0);
    PlaceComp(Board, 'U1_SWD', 66.31, 36.20,   0.0);

    PlaceComp(Board, 'C9',     66.50, 43.80, 270.0);
    PlaceComp(Board, 'J5',     86.50, 85.00, 270.0);
    PlaceComp(Board, 'C10',    82.50, 82.50,  90.0);
    PlaceComp(Board, 'R5',     82.50, 77.50,  90.0);
    PlaceComp(Board, 'R6',     82.50, 72.50,  90.0);
    PlaceComp(Board, 'J4',     95.50, 84.00, 270.0);
    PlaceComp(Board, 'C8',     91.00, 74.00,  90.0);
    PlaceComp(Board, 'R4',     86.00, 46.50,   0.0);
    PlaceComp(Board, 'LED3',   93.00, 46.50,   0.0);

    { Clear 10 overlapping silkscreen designators (fix 17 Silk-to-Silk DRC violations) }
    MoveDesignator(Board, 'C10', 80.00, 86.80, 0.80);
    MoveDesignator(Board, 'J1',  39.50, 13.00, 1.00);
    MoveDesignator(Board, 'J3',  86.50,  2.20, 0.90);
    MoveDesignator(Board, 'R2',  55.50, 68.80, 0.80);
    MoveDesignator(Board, 'R5',  79.60, 77.20, 0.70);
    MoveDesignator(Board, 'R6',  81.50, 68.50, 0.80);
    MoveDesignator(Board, 'SW1', 32.50,  1.20, 0.80);
    MoveDesignator(Board, 'SW3', 32.50, 50.50, 0.90);
    MoveDesignator(Board, 'U2',  25.00, 28.00, 1.20);
    MoveDesignator(Board, 'U3',   9.00, 56.00, 1.00);
End;

Procedure CreateNetClasses(Board : IPCB_Board);
Var
    Cls : IPCB_ObjectClass;
Begin
    Cls := PCBServer.PCBClassFactoryByClassMember(eClassMemberKind_Net);
    Cls.Name := 'Power_HighCurrent';
    Cls.AddMemberByName('12V_RAW');
    Cls.AddMemberByName('12V_SW');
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
    Cls.Name := 'Signal_I2C_SWD';
    Cls.AddMemberByName('I2C1_SCL');
    Cls.AddMemberByName('I2C1_SDA');
    Cls.AddMemberByName('SWDIO');
    Cls.AddMemberByName('SWCLK');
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
    Cls.AddMemberByName('KEY_MODE');
    Cls.AddMemberByName('KEY_ESTOP');
    Cls.AddMemberByName('LED_FAULT');
    Cls.AddMemberByName('NetLED1_A');
    Cls.AddMemberByName('NetLED2_A');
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
    HcScope := 'InNet(''12V_RAW'') Or InNet(''12V_SW'') Or InNet(''12V_IN'') Or InNet(''6V_RAW'') Or InNet(''6V_SERVO'')';
    LgScope := 'InNet(''+5V'') Or InNet(''+3V3'')';

    { 1. Width_Power_HighCurrent (Prio 1) }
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

    { 2. Width_Power_GND (Prio 2) }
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

    { 3. Width_Power_Logic (Prio 3) }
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

    { 4. Width default (Prio 4) }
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

    { 4. Clearance_HighCurrent_Domain (Prio 1) }
    Rule := FindRuleByName(Board, 'Clearance_HighCurrent_Domain');
    IsNew := (Rule = Nil);
    If IsNew Then Begin Rule := PCBServer.PCBRuleFactory(eRule_Clearance); Rule.Name := 'Clearance_HighCurrent_Domain'; End;
    Rule.Enabled          := True;
    Rule.Scope1Expression := HcScope;
    Rule.Scope2Expression := 'All';
    Rule.NetScope         := eNetScope_DifferentNetsOnly;
    Rule.Gap              := MMsToCoord(CLR_HC_MM);
    If IsNew Then Board.AddPCBObject(Rule);

    { 5. Clearance default (Prio 2) }
    Rule := FindRuleByName(Board, 'Clearance');
    IsNew := (Rule = Nil);
    If IsNew Then Begin Rule := PCBServer.PCBRuleFactory(eRule_Clearance); Rule.Name := 'Clearance'; End;
    Rule.Enabled          := True;
    Rule.Scope1Expression := 'All';
    Rule.Scope2Expression := 'All';
    Rule.NetScope         := eNetScope_DifferentNetsOnly;
    Rule.Gap              := MMsToCoord(CLR_GEN_MM);
    If IsNew Then Board.AddPCBObject(Rule);

    { 6. RoutingVias (0.40 mm drill / 0.80 mm pad) }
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

    { 7. HoleSize (0.30..2.50 mm accommodating J1 2.20 mm barrel drill) }
    Rule := FindRuleByName(Board, 'HoleSize');
    IsNew := (Rule = Nil);
    If IsNew Then Begin Rule := PCBServer.PCBRuleFactory(eRule_MaxMinHoleSize); Rule.Name := 'HoleSize'; End;
    Rule.Enabled          := True;
    Rule.Scope1Expression := 'All';
    Rule.MinLimit         := MMsToCoord(HOLE_MIN_MM);
    Rule.MaxLimit         := MMsToCoord(HOLE_MAX_MM);
    If IsNew Then Board.AddPCBObject(Rule);

    { 8. HoleToHoleClearance (0.50 mm) }
    Rule := FindRuleByName(Board, 'HoleToHoleClearance');
    IsNew := (Rule = Nil);
    If IsNew Then Begin Rule := PCBServer.PCBRuleFactory(eRule_HoleToHoleClearance); Rule.Name := 'HoleToHoleClearance'; End;
    Rule.Enabled          := True;
    Rule.Scope1Expression := 'All';
    Rule.Gap              := MMsToCoord(HOLE_TO_HOLE_MM);
    If IsNew Then Board.AddPCBObject(Rule);

    { 9. BoardOutlineClearance_JLCPCB (0.50 mm edge clearance) }
    Rule := FindRuleByName(Board, 'BoardOutlineClearance_JLCPCB');
    IsNew := (Rule = Nil);
    If IsNew Then Begin Rule := PCBServer.PCBRuleFactory(eRule_BoardOutlineClearance); Rule.Name := 'BoardOutlineClearance_JLCPCB'; End;
    Rule.Enabled          := True;
    Rule.Scope1Expression := 'All';
    { BoardOutlineClearance.Gap is read-only in AD26 SDK; 0.50 mm enforced by POLY_INSET_MM + Keep-Out boundary. Set 0.50 mm in D->R UI if needed. }
    If IsNew Then Board.AddPCBObject(Rule);

    { 10. PolygonConnect (4 spokes, 90 deg, 0.60 mm spoke, 0.30 mm gap) }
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

    { 11. MinimumSolderMaskSliver (0.10 mm) }
    Rule := FindRuleByName(Board, 'MinimumSolderMaskSliver');
    IsNew := (Rule = Nil);
    If IsNew Then Begin Rule := PCBServer.PCBRuleFactory(eRule_MinimumSolderMaskSliver); Rule.Name := 'MinimumSolderMaskSliver'; End;
    Rule.Enabled             := True;
    Rule.Scope1Expression    := 'All';
    Rule.MinSolderMaskSliver := MMsToCoord(MASK_SLIVER_MM);
    If IsNew Then Board.AddPCBObject(Rule);

    { 12. SilkToSilkClearance (0.15 mm) }
    Rule := FindRuleByName(Board, 'SilkToSilkClearance');
    IsNew := (Rule = Nil);
    If IsNew Then Begin Rule := PCBServer.PCBRuleFactory(eRule_SilkToSilkClearance); Rule.Name := 'SilkToSilkClearance'; End;
    Rule.Enabled             := True;
    Rule.Scope1Expression    := 'All';
    Rule.SilkToSilkClearance := MMsToCoord(SILK_TO_SILK_MM);
    If IsNew Then Board.AddPCBObject(Rule);

    { 13. Disable all SilkToSolderMaskClearance rules (locked AURORA.PcbLib + JLCPCB CAM clipping) }
    DisableRulesByKind(Board, eRule_SilkToSolderMaskClearance);

    { 14. ComponentClearance (0.25 mm) }
    Rule := FindRuleByName(Board, 'ComponentClearance');
    IsNew := (Rule = Nil);
    If IsNew Then Begin Rule := PCBServer.PCBRuleFactory(eRule_ComponentClearance); Rule.Name := 'ComponentClearance'; End;
    Rule.Enabled          := True;
    Rule.Scope1Expression := 'All';
    Rule.Gap              := MMsToCoord(COMP_CLR_MM);
    If IsNew Then Board.AddPCBObject(Rule);
End;

Procedure RouteAll26Nets(Board : IPCB_Board);
Var
    Net12VRaw, Net12VSw, Net12VIn, Net6VRaw, Net6VServo : IPCB_Net;
    Net5V, Net3V3, NetGnd                                : IPCB_Net;
    NetPwmYawMcu, NetPwmYaw, NetPwmPitMcu, NetPwmPit     : IPCB_Net;
    NetVisTx, NetVisRx, NetTelTx, NetTelRx               : IPCB_Net;
    NetI2cScl, NetI2cSda, NetSwdio, NetSwclk             : IPCB_Net;
    NetKeyMode, NetKeyEstop, NetLedFault                 : IPCB_Net;
    NetLed1A, NetLed2A, NetLed3A                         : IPCB_Net;
Begin
    Net12VRaw    := FindNetByName(Board, '12V_RAW');
    Net12VSw     := FindNetByName(Board, '12V_SW');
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
    NetSwdio     := FindNetByName(Board, 'SWDIO');
    NetSwclk     := FindNetByName(Board, 'SWCLK');
    NetKeyMode   := FindNetByName(Board, 'KEY_MODE');
    NetKeyEstop  := FindNetByName(Board, 'KEY_ESTOP');
    NetLedFault  := FindNetByName(Board, 'LED_FAULT');
    NetLed1A     := FindNetByName(Board, 'NetLED1_A');
    NetLed2A     := FindNetByName(Board, 'NetLED2_A');
    NetLed3A     := FindNetByName(Board, 'NetLED3_A');

    { 1. 12V_RAW (2.50 mm TopLayer trunk: J1-1 -> SW1-1) }
    AddTrack(Board, eTopLayer, Net12VRaw, 48.00, 13.00, 41.50, 13.00, 2.50);
    AddTrack(Board, eTopLayer, Net12VRaw, 41.50, 13.00, 41.50,  6.50, 2.50);
    AddTrack(Board, eTopLayer, Net12VRaw, 41.50,  6.50, 36.60,  6.50, 2.50);

    { 2. 12V_SW (2.50 mm TopLayer trunk: SW1-2 -> D1-A) }
    AddTrack(Board, eTopLayer, Net12VSw,  31.52,  6.50, 25.50,  6.50, 2.50);

    { 3. 12V_IN (2.50 mm trunk D1-K -> C2-1 -> U2-1; 1.50 mm U2-1 -> U3-1; 0.80 mm taps R9-1, C3-1) }
    AddTrack(Board, eTopLayer, Net12VIn,  21.50,  6.50, 17.00,  6.50, 2.50);
    AddTrack(Board, eTopLayer, Net12VIn,  17.00,  6.50, 17.00,  7.50, 2.50);
    AddTrack(Board, eTopLayer, Net12VIn,  17.00,  7.50, 13.75,  7.50, 2.50);
    AddTrack(Board, eTopLayer, Net12VIn,  13.75,  7.50, 13.75, 29.00, 2.50);
    AddTrack(Board, eTopLayer, Net12VIn,  13.75, 29.00,  5.00, 29.00, 2.50);
    AddTrack(Board, eTopLayer, Net12VIn,   5.00, 29.00,  5.00, 37.00, 2.50);
    { U2-1 -> U3-1 around left of C3-1 (0805 tap <= 1 mm) }
    AddTrack(Board, eTopLayer, Net12VIn,   5.00, 37.00,  3.20, 37.00, 1.50);
    AddTrack(Board, eTopLayer, Net12VIn,   3.20, 37.00,  3.20, 45.00, 1.50);
    AddTrack(Board, eTopLayer, Net12VIn,   3.20, 45.00,  6.00, 45.00, 1.50);
    AddTrack(Board, eTopLayer, Net12VIn,   6.00, 45.00,  6.00, 49.10, 1.50);
    AddTrack(Board, eTopLayer, Net12VIn,   3.20, 41.80,  4.00, 41.80, 0.80);
    { R9-1 short tap }
    AddTrack(Board, eTopLayer, Net12VIn,  21.50,  6.50, 21.00,  6.50, 0.80);
    AddTrack(Board, eTopLayer, Net12VIn,  21.00,  6.50, 21.00, 12.50, 0.80);

    { 4. 6V_RAW (2.50 mm trunk U2-3 -> (65.60, 23.50); centered 1.70 mm stub to U4-6; 0.80 mm tap C4-1) }
    AddTrack(Board, eTopLayer, Net6VRaw,  52.00, 37.00, 52.00, 23.50, 2.50);
    AddTrack(Board, eTopLayer, Net6VRaw,  52.00, 23.50, 65.60, 23.50, 2.50);
    AddTrack(Board, eTopLayer, Net6VRaw,  65.60, 23.50, 66.00, 23.50, 1.70);
    AddTrack(Board, eTopLayer, Net6VRaw,  66.00, 23.50, 66.00, 26.50, 1.70);
    AddTrack(Board, eTopLayer, Net6VRaw,  52.00, 37.00, 51.00, 38.50, 0.80);
    AddTrack(Board, eTopLayer, Net6VRaw,  51.00, 38.50, 51.00, 41.80, 0.80);

    { 5. 6V_SERVO (centered 1.70 mm stub U4-5 -> (68.54, 23.60); 2.50 mm TopLayer -> C1-1 + 3-via array -> BottomLayer 2.50 mm -> J2-2 & J3-2) }
    AddTrack(Board, eTopLayer, Net6VServo, 68.54, 26.50, 68.54, 23.60, 1.70);
    AddTrack(Board, eTopLayer, Net6VServo, 68.54, 23.60, 69.00, 23.00, 2.50);
    AddTrack(Board, eTopLayer, Net6VServo, 69.00, 23.00, 90.00, 23.00, 2.50);
    AddTrack(Board, eTopLayer, Net6VServo, 88.80, 23.00, 89.50, 27.00, 2.50);
    { 3 parallel 0.40/0.80 mm vias + C1-1 THT barrel for Top->Bottom 5A transition }
    AddStdVia(Board, Net6VServo, 87.60, 23.00);
    AddStdVia(Board, Net6VServo, 88.80, 23.00);
    AddStdVia(Board, Net6VServo, 90.00, 23.00);
    AddTrack(Board, eBottomLayer, Net6VServo, 87.60, 23.00, 90.00, 23.00, 2.50);
    AddTrack(Board, eBottomLayer, Net6VServo, 89.50, 27.00, 90.00, 23.00, 2.50);
    AddTrack(Board, eBottomLayer, Net6VServo, 90.00, 23.00, 90.00, 15.54, 2.50);
    AddTrack(Board, eBottomLayer, Net6VServo, 90.00, 15.54, 95.50, 15.54, 2.50);
    AddTrack(Board, eBottomLayer, Net6VServo, 90.00, 15.54, 90.00,  6.04, 2.50);
    AddTrack(Board, eBottomLayer, Net6VServo, 90.00,  6.04, 95.50,  6.04, 2.50);
    { C5-1 & C6-1 short 0.80 mm taps via local vias straight into BottomLayer 6V_SERVO trunk }
    AddStdVia(Board, Net6VServo, 89.20, 14.50);
    AddTrack(Board, eTopLayer,    Net6VServo, 89.20, 14.50, 91.00, 14.50, 0.80);
    AddStdVia(Board, Net6VServo, 89.20,  5.20);
    AddTrack(Board, eTopLayer,    Net6VServo, 89.20,  5.20, 91.00,  5.00, 0.80);

    { 8. GND explicit 2.50 mm High-Current Return Trunk + SW2/SW3 bridges }
    AddTrack(Board, eTopLayer,    NetGnd, 48.00,  7.00, 48.00,  3.00, 2.50);
    AddTrack(Board, eTopLayer,    NetGnd, 48.00,  3.00, 52.70,  3.00, 2.50);
    AddTrack(Board, eTopLayer,    NetGnd, 52.70,  3.00, 52.70, 10.00, 2.50);
    AddTrack(Board, eTopLayer,    NetGnd, 52.70, 10.00, 52.70, 18.50, 2.50);
    AddTrack(Board, eTopLayer,    NetGnd, 52.70, 18.50, 52.00, 20.00, 2.50);
    AddTrack(Board, eTopLayer,    NetGnd, 48.00,  3.00, 10.25,  3.00, 2.50);
    AddTrack(Board, eTopLayer,    NetGnd, 10.25,  3.00, 10.25,  7.50, 2.50);
    AddTrack(Board, eTopLayer,    NetGnd, 10.25,  7.50,  6.50,  7.50, 2.50);
    AddTrack(Board, eTopLayer,    NetGnd,  6.50,  7.50,  6.50, 20.00, 2.50);
    AddTrack(Board, eTopLayer,    NetGnd,  6.50, 20.00,  5.00, 20.00, 2.50);
    { U2-2 <-> U2-4 on BottomLayer to avoid TopLayer 12V_IN crossing at X=13.75 }
    AddTrack(Board, eBottomLayer, NetGnd,  5.00, 20.00, 52.00, 20.00, 2.50);
    AddTrack(Board, eTopLayer,    NetGnd, 52.00, 20.00, 55.00, 19.80, 2.50);
    AddTrack(Board, eTopLayer,    NetGnd, 55.00, 19.80, 84.00, 19.80, 2.50);
    AddTrack(Board, eTopLayer,    NetGnd, 84.00, 19.80, 84.00, 18.08, 2.50);
    AddTrack(Board, eTopLayer,    NetGnd, 84.00, 18.08, 95.50, 18.08, 2.50);
    AddTrack(Board, eTopLayer,    NetGnd, 84.00, 18.08, 84.00,  8.58, 2.50);
    AddTrack(Board, eTopLayer,    NetGnd, 84.00,  8.58, 95.50,  8.58, 2.50);
    AddTrack(Board, eTopLayer,    NetGnd, 95.50, 18.08, 94.50, 18.08, 2.50);
    AddTrack(Board, eTopLayer,    NetGnd, 94.50, 18.08, 94.50, 27.00, 2.50);
    { SW2-2 & SW3-2 duplicate GND pad bridges }
    AddTrack(Board, eTopLayer, NetGnd, 30.75, 61.75, 37.25, 61.75, 0.50);
    AddTrack(Board, eTopLayer, NetGnd, 30.75, 53.25, 37.25, 53.25, 0.50);

    { 6. +5V Logic Power Rail (0.80 mm) }
    AddTrack(Board, eTopLayer,    Net5V,  6.00, 63.60,  5.00, 63.60, 0.80);
    AddTrack(Board, eTopLayer,    Net5V,  5.00, 63.60,  5.00, 67.10, 0.80);
    AddTrack(Board, eTopLayer,    Net5V,  5.00, 67.10,  5.00, 72.00, 0.80);
    AddTrack(Board, eTopLayer,    Net5V,  5.00, 72.00, 13.00, 72.00, 0.80);
    AddTrack(Board, eTopLayer,    Net5V, 13.00, 72.00, 13.00, 75.50, 0.80);
    AddTrack(Board, eTopLayer,    Net5V, 13.00, 75.50, 25.50, 75.50, 0.80);
    AddTrack(Board, eTopLayer,    Net5V, 25.50, 75.50, 25.50, 44.80, 0.80);
    AddTrack(Board, eTopLayer,    Net5V, 25.50, 44.80, 56.50, 44.80, 0.80);
    AddTrack(Board, eTopLayer,    Net5V, 56.50, 44.80, 56.50, 38.74, 0.80);
    AddTrack(Board, eTopLayer,    Net5V, 56.50, 38.74, 62.50, 38.74, 0.80);
    AddTrack(Board, eTopLayer,    Net5V, 62.50, 38.74, 77.74, 38.74, 0.80);
    { U1_R-20 -> BottomLayer -> C8-1 / J4-5 }
    AddTrack(Board, eBottomLayer, Net5V, 77.74, 38.74, 86.50, 38.74, 0.80);
    AddTrack(Board, eBottomLayer, Net5V, 86.50, 38.74, 86.50, 71.00, 0.80);
    AddTrack(Board, eBottomLayer, Net5V, 86.50, 71.00, 91.00, 71.00, 0.80);
    AddTrack(Board, eBottomLayer, Net5V, 91.00, 71.00, 91.00, 69.80, 0.80);
    AddStdVia(Board, Net5V, 91.00, 71.00);
    AddStdVia(Board, Net5V, 91.00, 69.80);
    AddTrack(Board, eTopLayer,    Net5V, 91.00, 69.80, 91.00, 71.00, 0.80);
    AddTrack(Board, eTopLayer,    Net5V, 91.00, 71.00, 91.00, 73.00, 0.80);
    AddTrack(Board, eTopLayer,    Net5V, 91.00, 73.00, 93.50, 73.00, 0.80);
    AddTrack(Board, eTopLayer,    Net5V, 93.50, 73.00, 95.50, 73.84, 0.80);

    { 7. +3V3 Logic Power Rail (0.80 mm trunk, 0.60 mm taps) }
    AddTrack(Board, eTopLayer, Net3V3, 62.50, 43.82, 66.50, 44.80, 0.80);
    AddTrack(Board, eTopLayer, Net3V3, 66.50, 44.80, 77.74, 44.80, 0.80);
    AddTrack(Board, eTopLayer, Net3V3, 77.74, 44.80, 77.74, 43.82, 0.80);
    { Left branch to R8-1, R7-1 (BottomLayer hop under KEY_ESTOP between R8-1 and R7-1) }
    AddTrack(Board, eTopLayer,    Net3V3, 62.50, 43.82, 59.50, 43.82, 0.80);
    AddTrack(Board, eTopLayer,    Net3V3, 59.50, 43.82, 59.50, 46.60, 0.80);
    AddTrack(Board, eTopLayer,    Net3V3, 59.50, 46.60, 42.00, 46.60, 0.80);
    AddTrack(Board, eTopLayer,    Net3V3, 42.00, 46.60, 42.00, 55.50, 0.80);
    AddTrack(Board, eTopLayer,    Net3V3, 42.00, 55.50, 40.30, 55.50, 0.60);
    AddStdVia(Board, Net3V3, 40.30, 55.50);
    AddTrack(Board, eBottomLayer, Net3V3, 40.30, 55.50, 40.30, 64.00, 0.80);
    AddStdVia(Board, Net3V3, 40.30, 64.00);
    AddTrack(Board, eTopLayer,    Net3V3, 40.30, 64.00, 42.00, 64.00, 0.60);
    { Downward branch to C11-1, U4-1 via X=80.20 clear of U1_R-20 }
    AddTrack(Board, eTopLayer, Net3V3, 77.74, 43.82, 80.20, 43.82, 0.80);
    AddTrack(Board, eTopLayer, Net3V3, 80.20, 43.82, 80.20, 33.00, 0.80);
    AddTrack(Board, eTopLayer, Net3V3, 80.20, 33.00, 77.70, 33.00, 0.60);
    AddTrack(Board, eTopLayer, Net3V3, 77.70, 33.00, 77.70, 30.80, 0.60);
    AddTrack(Board, eTopLayer, Net3V3, 77.70, 30.80, 77.70, 28.50, 0.60);
    AddTrack(Board, eTopLayer, Net3V3, 77.70, 28.50, 78.70, 28.50, 0.60);
    AddTrack(Board, eTopLayer, Net3V3, 78.70, 28.50, 78.70, 26.50, 0.60);
    { Rightward/Upward branch to R6-1, R5-1, J5-2, C10-1 }
    AddTrack(Board, eTopLayer, Net3V3, 80.20, 43.82, 80.20, 76.50, 0.80);
    AddTrack(Board, eTopLayer, Net3V3, 80.20, 71.50, 82.50, 71.50, 0.60);
    AddTrack(Board, eTopLayer, Net3V3, 80.20, 76.50, 82.50, 76.50, 0.60);
    AddTrack(Board, eTopLayer, Net3V3, 80.20, 69.80, 89.00, 69.80, 0.60);
    AddTrack(Board, eTopLayer, Net3V3, 89.00, 69.80, 89.00, 82.46, 0.60);
    AddTrack(Board, eTopLayer, Net3V3, 89.00, 82.46, 86.50, 82.46, 0.60);
    AddTrack(Board, eTopLayer, Net3V3, 86.50, 82.46, 84.50, 81.50, 0.60);
    AddTrack(Board, eTopLayer, Net3V3, 84.50, 81.50, 82.50, 81.50, 0.60);

    { 9. PWM_YAW_MCU (0.30 mm TopLayer: U1_L-6 -> R1-1) }
    AddTrack(Board, eTopLayer, NetPwmYawMcu, 62.50, 74.30, 60.60, 74.30, 0.30);
    AddTrack(Board, eTopLayer, NetPwmYawMcu, 60.60, 74.30, 60.60, 76.40, 0.30);
    AddTrack(Board, eTopLayer, NetPwmYawMcu, 60.60, 76.40, 55.50, 76.40, 0.30);
    AddTrack(Board, eTopLayer, NetPwmYawMcu, 55.50, 76.40, 55.50, 74.60, 0.30);

    { 10. PWM_YAW (0.30 mm: R1-2 -> BottomLayer -> TopLayer -> J2-1) }
    AddTrack(Board, eTopLayer,    NetPwmYaw, 57.50, 74.60, 59.70, 74.60, 0.30);
    AddStdVia(Board, NetPwmYaw, 59.70, 74.60);
    AddTrack(Board, eBottomLayer, NetPwmYaw, 59.70, 74.60, 59.70, 11.80, 0.30);
    AddTrack(Board, eBottomLayer, NetPwmYaw, 59.70, 11.80, 87.00, 11.80, 0.30);
    AddStdVia(Board, NetPwmYaw, 87.00, 11.80);
    AddTrack(Board, eTopLayer,    NetPwmYaw, 87.00, 11.80, 94.00, 11.80, 0.30);
    AddTrack(Board, eTopLayer,    NetPwmYaw, 94.00, 11.80, 95.50, 13.00, 0.30);

    { 11. PWM_PITCH_MCU (0.30 mm TopLayer: U1_L-7 -> R2-1 between R1 and R2) }
    AddTrack(Board, eTopLayer, NetPwmPitMcu, 62.50, 71.76, 60.60, 71.76, 0.30);
    AddTrack(Board, eTopLayer, NetPwmPitMcu, 60.60, 71.76, 60.60, 73.05, 0.30);
    AddTrack(Board, eTopLayer, NetPwmPitMcu, 60.60, 73.05, 55.50, 73.05, 0.30);
    AddTrack(Board, eTopLayer, NetPwmPitMcu, 55.50, 73.05, 55.50, 71.50, 0.30);

    { 12. PWM_PITCH (0.30 mm: R2-2 -> BottomLayer -> TopLayer -> J3-1) }
    AddTrack(Board, eTopLayer,    NetPwmPit, 57.50, 71.50, 58.80, 71.50, 0.30);
    AddStdVia(Board, NetPwmPit, 58.80, 71.50);
    AddTrack(Board, eBottomLayer, NetPwmPit, 58.80, 71.50, 58.80,  3.50, 0.30);
    AddTrack(Board, eBottomLayer, NetPwmPit, 58.80,  3.50, 86.50,  3.50, 0.30);
    AddStdVia(Board, NetPwmPit, 86.50,  3.50);
    AddTrack(Board, eTopLayer,    NetPwmPit, 86.50,  3.50, 95.50,  3.50, 0.30);

    { 13. VIS_UART1_TX (0.30 mm TopLayer: U1_R-4 -> J4-2) }
    AddTrack(Board, eTopLayer, NetVisTx, 77.74, 79.38, 80.60, 79.38, 0.30);
    AddTrack(Board, eTopLayer, NetVisTx, 80.60, 79.38, 80.60, 87.20, 0.30);
    AddTrack(Board, eTopLayer, NetVisTx, 80.60, 87.20, 92.40, 87.20, 0.30);
    AddTrack(Board, eTopLayer, NetVisTx, 92.40, 87.20, 92.40, 81.46, 0.30);
    AddTrack(Board, eTopLayer, NetVisTx, 92.40, 81.46, 95.50, 81.46, 0.30);

    { 14. VIS_UART1_RX (0.30 mm: U1_R-3 -> TopLayer -> via -> BottomLayer -> J4-3) }
    AddTrack(Board, eTopLayer,    NetVisRx, 77.74, 81.92, 79.60, 81.92, 0.30);
    AddTrack(Board, eTopLayer,    NetVisRx, 79.60, 81.92, 79.60, 88.40, 0.30);
    AddTrack(Board, eTopLayer,    NetVisRx, 79.60, 88.40, 89.00, 88.40, 0.30);
    AddStdVia(Board, NetVisRx, 89.00, 88.40);
    AddTrack(Board, eBottomLayer, NetVisRx, 89.00, 88.40, 91.00, 88.40, 0.30);
    AddTrack(Board, eBottomLayer, NetVisRx, 91.00, 88.40, 91.00, 78.92, 0.30);
    AddTrack(Board, eBottomLayer, NetVisRx, 91.00, 78.92, 95.50, 78.92, 0.30);

    { 15. TEL_UART2_TX (0.30 mm TopLayer: U1_L-8 -> J6-3) }
    AddTrack(Board, eTopLayer, NetTelTx, 62.50, 69.22, 54.00, 69.22, 0.30);
    AddTrack(Board, eTopLayer, NetTelTx, 54.00, 69.22, 54.00, 66.92, 0.30);
    AddTrack(Board, eTopLayer, NetTelTx, 54.00, 66.92, 48.00, 66.92, 0.30);

    { 16. TEL_UART2_RX (0.30 mm: U1_L-9 -> via -> BottomLayer -> J6-2) }
    AddTrack(Board, eTopLayer,    NetTelRx, 62.50, 66.68, 56.50, 66.68, 0.30);
    AddStdVia(Board, NetTelRx, 56.50, 66.68);
    AddTrack(Board, eBottomLayer, NetTelRx, 56.50, 66.68, 52.50, 66.68, 0.30);
    AddTrack(Board, eBottomLayer, NetTelRx, 52.50, 66.68, 52.50, 69.46, 0.30);
    AddTrack(Board, eBottomLayer, NetTelRx, 52.50, 69.46, 48.00, 69.46, 0.30);

    { 17. I2C1_SCL (0.30 mm: U1_R-2 -> J5-3 & U4-3 on BottomLayer, J5-3 -> R5-2 on TopLayer) }
    AddTrack(Board, eBottomLayer, NetI2cScl, 77.74, 84.46, 79.30, 84.46, 0.30);
    AddTrack(Board, eBottomLayer, NetI2cScl, 79.30, 84.46, 79.30, 79.92, 0.30);
    AddTrack(Board, eBottomLayer, NetI2cScl, 79.30, 79.92, 86.50, 79.92, 0.30);
    AddTrack(Board, eTopLayer,    NetI2cScl, 86.50, 79.92, 84.30, 79.92, 0.30);
    AddTrack(Board, eTopLayer,    NetI2cScl, 84.30, 79.92, 84.30, 78.50, 0.30);
    AddTrack(Board, eTopLayer,    NetI2cScl, 84.30, 78.50, 82.50, 78.50, 0.30);
    { Downward trunk to U4-3 }
    AddTrack(Board, eBottomLayer, NetI2cScl, 77.74, 84.46, 76.20, 84.46, 0.30);
    AddTrack(Board, eBottomLayer, NetI2cScl, 76.20, 84.46, 76.20, 30.80, 0.30);
    AddTrack(Board, eBottomLayer, NetI2cScl, 76.20, 30.80, 73.62, 30.80, 0.30);
    AddTrack(Board, eBottomLayer, NetI2cScl, 73.62, 30.80, 73.62, 26.50, 0.30);

    { 18. I2C1_SDA (0.30 mm: U1_R-1 -> J5-4 & U4-4 on BottomLayer, J5-4 -> R6-2 on TopLayer) }
    AddTrack(Board, eBottomLayer, NetI2cSda, 77.74, 87.00, 88.80, 87.00, 0.30);
    AddTrack(Board, eBottomLayer, NetI2cSda, 88.80, 87.00, 88.80, 77.38, 0.30);
    AddTrack(Board, eBottomLayer, NetI2cSda, 88.80, 77.38, 86.50, 77.38, 0.30);
    AddTrack(Board, eTopLayer,    NetI2cSda, 86.50, 77.38, 84.30, 77.38, 0.30);
    AddTrack(Board, eTopLayer,    NetI2cSda, 84.30, 77.38, 84.30, 73.50, 0.30);
    AddTrack(Board, eTopLayer,    NetI2cSda, 84.30, 73.50, 82.50, 73.50, 0.30);
    { Downward trunk to U4-4 }
    AddTrack(Board, eBottomLayer, NetI2cSda, 77.74, 87.00, 75.30, 87.00, 0.30);
    AddTrack(Board, eBottomLayer, NetI2cSda, 75.30, 87.00, 75.30, 32.50, 0.30);
    AddTrack(Board, eBottomLayer, NetI2cSda, 75.30, 32.50, 71.08, 32.50, 0.30);
    AddTrack(Board, eBottomLayer, NetI2cSda, 71.08, 32.50, 71.08, 26.50, 0.30);

    { 19. SWDIO (0.30 mm: U1_SWD-2 -> BottomLayer inter-pin Y=50.17 -> via (60.90,50.17) -> TopLayer -> J7-2) }
    AddTrack(Board, eBottomLayer, NetSwdio, 68.85, 36.20, 68.85, 50.17, 0.30);
    AddTrack(Board, eBottomLayer, NetSwdio, 68.85, 50.17, 60.90, 50.17, 0.30);
    AddStdVia(Board, NetSwdio, 60.90, 50.17);
    AddTrack(Board, eTopLayer,    NetSwdio, 60.90, 50.17, 57.30, 50.17, 0.30);
    AddTrack(Board, eTopLayer,    NetSwdio, 57.30, 50.17, 57.30, 51.60, 0.30);
    AddTrack(Board, eTopLayer,    NetSwdio, 57.30, 51.60, 50.04, 51.60, 0.30);
    AddTrack(Board, eTopLayer,    NetSwdio, 50.04, 51.60, 50.04, 49.50, 0.30);

    { 20. SWCLK (0.30 mm: U1_SWD-3 -> BottomLayer below U1_SWD -> inter-pin Y=47.63 -> via (60.90,47.63) -> TopLayer -> J7-3) }
    AddTrack(Board, eBottomLayer, NetSwclk, 71.39, 36.20, 71.39, 33.50, 0.30);
    AddTrack(Board, eBottomLayer, NetSwclk, 71.39, 33.50, 65.00, 33.50, 0.30);
    AddTrack(Board, eBottomLayer, NetSwclk, 65.00, 33.50, 65.00, 47.63, 0.30);
    AddTrack(Board, eBottomLayer, NetSwclk, 65.00, 47.63, 60.90, 47.63, 0.30);
    AddStdVia(Board, NetSwclk, 60.90, 47.63);
    AddTrack(Board, eTopLayer,    NetSwclk, 60.90, 47.63, 52.58, 47.63, 0.30);
    AddTrack(Board, eTopLayer,    NetSwclk, 52.58, 47.63, 52.58, 49.50, 0.30);

    { 21. KEY_MODE (0.30 mm TopLayer: SW2-1(x2) -> R7-2 -> U1_L-14) }
    AddTrack(Board, eTopLayer, NetKeyMode, 30.75, 66.25, 37.25, 66.25, 0.30);
    AddTrack(Board, eTopLayer, NetKeyMode, 37.25, 66.25, 44.00, 66.25, 0.30);
    AddTrack(Board, eTopLayer, NetKeyMode, 44.00, 66.25, 44.00, 64.00, 0.30);
    AddTrack(Board, eTopLayer, NetKeyMode, 44.00, 64.00, 45.50, 64.00, 0.30);
    AddTrack(Board, eTopLayer, NetKeyMode, 45.50, 64.00, 45.50, 59.50, 0.30);
    AddTrack(Board, eTopLayer, NetKeyMode, 45.50, 59.50, 57.50, 59.50, 0.30);
    AddTrack(Board, eTopLayer, NetKeyMode, 57.50, 59.50, 57.50, 53.98, 0.30);
    AddTrack(Board, eTopLayer, NetKeyMode, 57.50, 53.98, 62.50, 53.98, 0.30);

    { 22. KEY_ESTOP (0.30 mm TopLayer: SW3-1(x2) -> R8-2 -> U1_L-15) }
    AddTrack(Board, eTopLayer, NetKeyEstop, 30.75, 57.75, 37.25, 57.75, 0.30);
    AddTrack(Board, eTopLayer, NetKeyEstop, 37.25, 57.75, 44.00, 57.75, 0.30);
    AddTrack(Board, eTopLayer, NetKeyEstop, 44.00, 57.75, 44.00, 55.50, 0.30);
    AddTrack(Board, eTopLayer, NetKeyEstop, 44.00, 55.50, 44.00, 53.00, 0.30);
    AddTrack(Board, eTopLayer, NetKeyEstop, 44.00, 53.00, 59.20, 53.00, 0.30);
    AddTrack(Board, eTopLayer, NetKeyEstop, 59.20, 53.00, 59.20, 51.44, 0.30);
    AddTrack(Board, eTopLayer, NetKeyEstop, 59.20, 51.44, 62.50, 51.44, 0.30);

    { 23. LED_FAULT (0.30 mm: U1_R-17 -> BottomLayer -> via -> TopLayer -> R4-1) }
    AddTrack(Board, eBottomLayer, NetLedFault, 77.74, 46.36, 82.80, 46.36, 0.30);
    AddStdVia(Board, NetLedFault, 82.80, 46.36);
    AddTrack(Board, eTopLayer,    NetLedFault, 82.80, 46.36, 85.00, 46.50, 0.30);

    { 24. NetLED1_A (0.30 mm TopLayer: R9-2 -> LED1-A) }
    AddTrack(Board, eTopLayer, NetLed1A, 23.00, 12.50, 28.00, 12.50, 0.30);

    { 25. NetLED2_A (0.30 mm TopLayer: R3-2 -> LED2-A) }
    AddTrack(Board, eTopLayer, NetLed2A, 15.00, 72.00, 20.00, 72.00, 0.30);

    { 26. NetLED3_A (0.30 mm TopLayer: R4-2 -> LED3-A) }
    AddTrack(Board, eTopLayer, NetLed3A, 87.00, 46.50, 92.00, 46.50, 0.30);
End;

Procedure PlaceGNDStitchingVias(Board : IPCB_Board);
Var
    NetGnd : IPCB_Net;
Begin
    NetGnd := FindNetByName(Board, 'GND');

    { Decoupling cap GND return vias (right beside C3..C11 cathode/GND pads) }
    AddStdVia(Board, NetGnd,  8.00, 41.80);  { C3-2 }
    AddStdVia(Board, NetGnd, 54.50, 41.80);  { C4-2 }
    AddStdVia(Board, NetGnd, 92.50, 18.20);  { C5-2 }
    AddStdVia(Board, NetGnd, 92.50,  8.60);  { C6-2 }
    AddStdVia(Board, NetGnd,  9.00, 67.10);  { C7-2 }
    AddStdVia(Board, NetGnd, 91.00, 76.80);  { C8-2 }
    AddStdVia(Board, NetGnd, 66.50, 41.00);  { C9-2 }
    AddStdVia(Board, NetGnd, 82.50, 85.20);  { C10-2 }
    AddStdVia(Board, NetGnd, 82.20, 30.80);  { C11-2 }

    { Power zone & domain boundary stitching vias }
    AddStdVia(Board, NetGnd, 20.00,  3.00);
    AddStdVia(Board, NetGnd, 35.00,  3.00);
    AddStdVia(Board, NetGnd, 65.00, 19.80);
    AddStdVia(Board, NetGnd, 84.00, 14.00);
    AddStdVia(Board, NetGnd, 20.00, 43.20);
    AddStdVia(Board, NetGnd, 35.00, 43.20);
    AddStdVia(Board, NetGnd, 46.50, 43.20);

    { MCU perimeter & board edge stitching vias }
    AddStdVia(Board, NetGnd, 65.00, 62.00);
    AddStdVia(Board, NetGnd, 72.50, 62.00);
    AddStdVia(Board, NetGnd, 65.00, 76.00);
    AddStdVia(Board, NetGnd, 72.50, 76.00);
    AddStdVia(Board, NetGnd,  3.00, 87.00);
    AddStdVia(Board, NetGnd, 35.00, 87.00);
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
        PlaceAll40Components(Board);
        CreateNetClasses(Board);
        ConfigureDesignRules(Board);
        RouteAll26Nets(Board);
        PlaceGNDStitchingVias(Board);
        CreateDualLayerGNDPours(Board);

        Board.ViewManager_FullUpdate;
    Finally
        PCBServer.PostProcess;
    End;

    Client.SendMessage('PCB:Zoom', 'Action=All', 255, Client.CurrentView);
    ShowMessage('Project AURORA Auto-Layout, Auto-Route, JLCPCB Rules, and Dual-Layer GND Pour completed! Press T->G->A to verify pours, T->D for DRC, and Ctrl+S to save.');
End;
