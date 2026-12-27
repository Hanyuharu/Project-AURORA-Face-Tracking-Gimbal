{ Project AURORA Carrier Board - One-Click AD26 Footprint Generator }
{ Usage: Open AURORA.PcbLib, then File -> Run Script -> CreateAURORAFootprints }

Function BeginFootprint(Lib : IPCB_Library; CompName : String; CompDesc : String) : IPCB_LibComponent;
Var
    Comp : IPCB_LibComponent;
Begin
    If Lib.GetComponentByName(CompName) <> Nil Then
    Begin
        Result := Nil;
        Exit;
    End;

    Comp := PCBServer.CreatePCBLibComp;
    Comp.Name := CompName;
    Comp.Description := CompDesc;
    Lib.RegisterComponent(Comp);
    Result := Comp;
End;

Procedure AddSmdPad(Comp : IPCB_LibComponent; PadName : String; Xmm : Double; Ymm : Double; Wmm : Double; Hmm : Double);
Var
    Pad : IPCB_Pad;
Begin
    Pad := PCBServer.PCBObjectFactory(ePadObject, eNoDimension, eCreate_Default);
    Pad.Name := PadName;
    Pad.X := MMsToCoord(Xmm);
    Pad.Y := MMsToCoord(Ymm);
    Pad.Mode := ePadMode_Simple;
    Pad.TopShape := eRectangular;
    Pad.TopXSize := MMsToCoord(Wmm);
    Pad.TopYSize := MMsToCoord(Hmm);
    Pad.HoleSize := 0;
    Pad.Layer := eTopLayer;
    Comp.AddPCBObject(Pad);
End;

Procedure AddThtPad(Comp : IPCB_LibComponent; PadName : String; Xmm : Double; Ymm : Double; Wmm : Double; Hmm : Double; Holemm : Double; IsRect : Boolean);
Var
    Pad : IPCB_Pad;
Begin
    Pad := PCBServer.PCBObjectFactory(ePadObject, eNoDimension, eCreate_Default);
    Pad.Name := PadName;
    Pad.X := MMsToCoord(Xmm);
    Pad.Y := MMsToCoord(Ymm);
    Pad.Mode := ePadMode_Simple;
    If IsRect Then
        Pad.TopShape := eRectangular
    Else
        Pad.TopShape := eRounded;
    Pad.TopXSize := MMsToCoord(Wmm);
    Pad.TopYSize := MMsToCoord(Hmm);
    Pad.HoleSize := MMsToCoord(Holemm);
    Pad.Plated := True;
    Pad.Layer := eMultiLayer;
    Comp.AddPCBObject(Pad);
End;

Procedure AddSilkLine(Comp : IPCB_LibComponent; X1mm : Double; Y1mm : Double; X2mm : Double; Y2mm : Double; Wmm : Double);
Var
    Track : IPCB_Track;
Begin
    Track := PCBServer.PCBObjectFactory(eTrackObject, eNoDimension, eCreate_Default);
    Track.X1 := MMsToCoord(X1mm);
    Track.Y1 := MMsToCoord(Y1mm);
    Track.X2 := MMsToCoord(X2mm);
    Track.Y2 := MMsToCoord(Y2mm);
    Track.Width := MMsToCoord(Wmm);
    Track.Layer := eTopOverlay;
    Comp.AddPCBObject(Track);
End;

Procedure AddSilkRect(Comp : IPCB_LibComponent; X1mm : Double; Y1mm : Double; X2mm : Double; Y2mm : Double; Wmm : Double);
Begin
    AddSilkLine(Comp, X1mm, Y1mm, X2mm, Y1mm, Wmm);
    AddSilkLine(Comp, X2mm, Y1mm, X2mm, Y2mm, Wmm);
    AddSilkLine(Comp, X2mm, Y2mm, X1mm, Y2mm, Wmm);
    AddSilkLine(Comp, X1mm, Y2mm, X1mm, Y1mm, Wmm);
End;

Procedure AddSilkCircle(Comp : IPCB_LibComponent; Xcmm : Double; Ycmm : Double; Rmm : Double; Wmm : Double);
Var
    Arc : IPCB_Arc;
Begin
    Arc := PCBServer.PCBObjectFactory(eArcObject, eNoDimension, eCreate_Default);
    Arc.XCenter := MMsToCoord(Xcmm);
    Arc.YCenter := MMsToCoord(Ycmm);
    Arc.Radius := MMsToCoord(Rmm);
    Arc.LineWidth := MMsToCoord(Wmm);
    Arc.StartAngle := 0;
    Arc.EndAngle := 360;
    Arc.Layer := eTopOverlay;
    Comp.AddPCBObject(Arc);
End;

Procedure AddPlusMark(Comp : IPCB_LibComponent; Xcmm : Double; Ycmm : Double; Halfmm : Double);
Begin
    AddSilkLine(Comp, Xcmm - Halfmm, Ycmm, Xcmm + Halfmm, Ycmm, 0.2);
    AddSilkLine(Comp, Xcmm, Ycmm - Halfmm, Xcmm, Ycmm + Halfmm, 0.2);
End;

Procedure CreateHeaderPads(Comp : IPCB_LibComponent; PinCount : Integer);
Var
    i : Integer;
    MaxX : Double;
Begin
    For i := 1 To PinCount Do
    Begin
        AddThtPad(Comp, IntToStr(i), (i - 1) * 2.54, 0.0, 1.7, 1.7, 1.0, (i = 1));
    End;
    MaxX := (PinCount - 1) * 2.54 + 1.27;
    AddSilkRect(Comp, -1.27, -1.4, MaxX, 1.4, 0.15);
End;

Procedure CreateAURORAFootprints;
Var
    CurrentLib   : IPCB_Library;
    Comp         : IPCB_LibComponent;
    LastComp     : IPCB_LibComponent;
    CreatedCount : Integer;
    SkippedCount : Integer;
Begin
    If PCBServer = Nil Then
    Begin
        ShowError('PCB Server is not available.');
        Exit;
    End;

    CurrentLib := PCBServer.GetCurrentPCBLibrary;
    If CurrentLib = Nil Then
    Begin
        ShowError('No active PCB Library found. Please open and focus AURORA.PcbLib first.');
        Exit;
    End;

    CreatedCount := 0;
    SkippedCount := 0;
    LastComp := Nil;

    PCBServer.PreProcess;
    Try
        { 1. 0805 (hand-solder friendly SMD R/C) }
        Comp := BeginFootprint(CurrentLib, '0805', 'SMD 0805 Resistor/Capacitor (Hand-Solder)');
        If Comp <> Nil Then
        Begin
            AddSmdPad(Comp, '1', -1.0, 0.0, 1.2, 1.4);
            AddSmdPad(Comp, '2',  1.0, 0.0, 1.2, 1.4);
            AddSilkLine(Comp, -0.4,  0.95,  0.4,  0.95, 0.15);
            AddSilkLine(Comp, -0.4, -0.95,  0.4, -0.95, 0.15);
            AddSilkLine(Comp, -1.8, -0.95, -1.8,  0.95, 0.15);
            AddSilkLine(Comp, -1.8,  0.95, -1.2,  0.95, 0.15);
            AddSilkLine(Comp, -1.8, -0.95, -1.2, -0.95, 0.15);
            AddSilkLine(Comp,  1.8, -0.95,  1.8,  0.95, 0.15);
            AddSilkLine(Comp,  1.2,  0.95,  1.8,  0.95, 0.15);
            AddSilkLine(Comp,  1.2, -0.95,  1.8, -0.95, 0.15);
            LastComp := Comp;
            CreatedCount := CreatedCount + 1;
        End
        Else
            SkippedCount := SkippedCount + 1;

        { 2. 0805_LED (A/K pads with cathode bar and plus mark) }
        Comp := BeginFootprint(CurrentLib, '0805_LED', 'SMD 0805 LED (A=Anode, K=Cathode)');
        If Comp <> Nil Then
        Begin
            AddSmdPad(Comp, 'A', -1.0, 0.0, 1.2, 1.4);
            AddSmdPad(Comp, 'K',  1.0, 0.0, 1.2, 1.4);
            AddSilkLine(Comp, -0.4,  0.95, 0.4,  0.95, 0.15);
            AddSilkLine(Comp, -0.4, -0.95, 0.4, -0.95, 0.15);
            AddSilkLine(Comp,  1.85, -0.9, 1.85,  0.9, 0.35);
            AddPlusMark(Comp, -2.1, 0.0, 0.35);
            LastComp := Comp;
            CreatedCount := CreatedCount + 1;
        End
        Else
            SkippedCount := SkippedCount + 1;

        { 3. DO-214AC(SMA) (SS54 Schottky diode A/K) }
        Comp := BeginFootprint(CurrentLib, 'DO-214AC(SMA)', 'SMD DO-214AC SMA Diode (A=Anode, K=Cathode)');
        If Comp <> Nil Then
        Begin
            AddSmdPad(Comp, 'A', -2.0, 0.0, 2.0, 1.8);
            AddSmdPad(Comp, 'K',  2.0, 0.0, 2.0, 1.8);
            AddSilkRect(Comp, -3.2, -1.4, 3.2, 1.4, 0.15);
            AddSilkLine(Comp, 3.15, -1.4, 3.15, 1.4, 0.3);
            AddSilkLine(Comp, 3.5,  -1.4, 3.5,  1.4, 0.3);
            LastComp := Comp;
            CreatedCount := CreatedCount + 1;
        End
        Else
            SkippedCount := SkippedCount + 1;

        { 4. CAP_ELEC_D8_P3.5_THT (470uF/25V) }
        Comp := BeginFootprint(CurrentLib, 'CAP_ELEC_D8_P3.5_THT', 'Electrolytic Cap D8mm P3.5mm THT');
        If Comp <> Nil Then
        Begin
            AddThtPad(Comp, '1', -1.75, 0.0, 1.8, 1.8, 1.0, True);
            AddThtPad(Comp, '2',  1.75, 0.0, 1.8, 1.8, 1.0, False);
            AddSilkCircle(Comp, 0.0, 0.0, 4.2, 0.15);
            AddPlusMark(Comp, -3.1, 1.5, 0.4);
            LastComp := Comp;
            CreatedCount := CreatedCount + 1;
        End
        Else
            SkippedCount := SkippedCount + 1;

        { 5. CAP_ELEC_D10_P5_THT (1000uF/16V) }
        Comp := BeginFootprint(CurrentLib, 'CAP_ELEC_D10_P5_THT', 'Electrolytic Cap D10mm P5.0mm THT');
        If Comp <> Nil Then
        Begin
            AddThtPad(Comp, '1', -2.5, 0.0, 2.0, 2.0, 1.0, True);
            AddThtPad(Comp, '2',  2.5, 0.0, 2.0, 2.0, 1.0, False);
            AddSilkCircle(Comp, 0.0, 0.0, 5.2, 0.15);
            AddPlusMark(Comp, -3.8, 2.0, 0.45);
            LastComp := Comp;
            CreatedCount := CreatedCount + 1;
        End
        Else
            SkippedCount := SkippedCount + 1;

        { 6. HDR-1x3_2.54mm_THT }
        Comp := BeginFootprint(CurrentLib, 'HDR-1x3_2.54mm_THT', 'Pin Header 1x3 2.54mm THT');
        If Comp <> Nil Then
        Begin
            CreateHeaderPads(Comp, 3);
            LastComp := Comp;
            CreatedCount := CreatedCount + 1;
        End
        Else
            SkippedCount := SkippedCount + 1;

        { 7. HDR-1x4_2.54mm_THT }
        Comp := BeginFootprint(CurrentLib, 'HDR-1x4_2.54mm_THT', 'Pin Header 1x4 2.54mm THT');
        If Comp <> Nil Then
        Begin
            CreateHeaderPads(Comp, 4);
            LastComp := Comp;
            CreatedCount := CreatedCount + 1;
        End
        Else
            SkippedCount := SkippedCount + 1;

        { 8. HDR-1x6_2.54mm_THT }
        Comp := BeginFootprint(CurrentLib, 'HDR-1x6_2.54mm_THT', 'Pin Header 1x6 2.54mm THT');
        If Comp <> Nil Then
        Begin
            CreateHeaderPads(Comp, 6);
            LastComp := Comp;
            CreatedCount := CreatedCount + 1;
        End
        Else
            SkippedCount := SkippedCount + 1;

        { 9. HDR-1x20_2.54mm_THT (legacy v2.2 backward-safe) }
        Comp := BeginFootprint(CurrentLib, 'HDR-1x20_2.54mm_THT', 'Pin Header 1x20 2.54mm THT');
        If Comp <> Nil Then
        Begin
            CreateHeaderPads(Comp, 20);
            LastComp := Comp;
            CreatedCount := CreatedCount + 1;
        End
        Else
            SkippedCount := SkippedCount + 1;

        { 9b. HDR-1x19_2.54mm_THT (v2.3 real-hardware STM32F401 19-pin socket) }
        Comp := BeginFootprint(CurrentLib, 'HDR-1x19_2.54mm_THT', 'Pin Header 1x19 2.54mm THT (STM32F401 19P)');
        If Comp <> Nil Then
        Begin
            CreateHeaderPads(Comp, 19);
            LastComp := Comp;
            CreatedCount := CreatedCount + 1;
        End
        Else
            SkippedCount := SkippedCount + 1;

        { 10. MOD_INA219_6P_TERM_THT (6-pin 2.54mm header + 25.5x22.5mm module outline) }
        Comp := BeginFootprint(CurrentLib, 'MOD_INA219_6P_TERM_THT', 'INA219 Module 6P 2.54mm Header THT');
        If Comp <> Nil Then
        Begin
            CreateHeaderPads(Comp, 6);
            AddSilkRect(Comp, -6.4, -2.5, 19.1, 20.0, 0.15);
            LastComp := Comp;
            CreatedCount := CreatedCount + 1;
        End
        Else
            SkippedCount := SkippedCount + 1;

        { 11. SW_TACT_6x6mm_THT (4-pin tactile switch, pairs 1-1 and 2-2) }
        Comp := BeginFootprint(CurrentLib, 'SW_TACT_6x6mm_THT', 'Tactile Switch 6x6mm 4-Pin THT');
        If Comp <> Nil Then
        Begin
            AddThtPad(Comp, '1', -3.25,  2.25, 1.8, 1.8, 1.0, True);
            AddThtPad(Comp, '1',  3.25,  2.25, 1.8, 1.8, 1.0, False);
            AddThtPad(Comp, '2', -3.25, -2.25, 1.8, 1.8, 1.0, False);
            AddThtPad(Comp, '2',  3.25, -2.25, 1.8, 1.8, 1.0, False);
            AddSilkRect(Comp, -3.0, -3.0, 3.0, 3.0, 0.15);
            LastComp := Comp;
            CreatedCount := CreatedCount + 1;
        End
        Else
            SkippedCount := SkippedCount + 1;

        { 12. DC-005_THT (VERIFY PIN POSITIONS WITH CALIPER) }
        Comp := BeginFootprint(CurrentLib, 'DC-005_THT', 'DC-005 5.5x2.1mm Power Jack THT (Verify with caliper)');
        If Comp <> Nil Then
        Begin
            AddThtPad(Comp, '1', 0.0,  0.0, 3.4, 3.4, 2.2, True);
            AddThtPad(Comp, '2', 0.0, -6.0, 3.4, 3.4, 2.2, False);
            AddThtPad(Comp, '3', 4.7, -3.0, 3.4, 3.4, 2.2, False);
            AddSilkRect(Comp, -4.5, -11.5, 4.5, 3.0, 0.15);
            LastComp := Comp;
            CreatedCount := CreatedCount + 1;
        End
        Else
            SkippedCount := SkippedCount + 1;

        { 13. SW_POWER_THT (2-pin 5.08mm pitch - VERIFY WITH CALIPER) }
        Comp := BeginFootprint(CurrentLib, 'SW_POWER_THT', 'Power Switch 2P 5.08mm THT (Verify with caliper)');
        If Comp <> Nil Then
        Begin
            AddThtPad(Comp, '1', 0.0,  0.0, 2.6, 2.6, 1.3, True);
            AddThtPad(Comp, '2', 5.08, 0.0, 2.6, 2.6, 1.3, False);
            AddSilkRect(Comp, -2.5, -3.5, 7.58, 3.5, 0.15);
            LastComp := Comp;
            CreatedCount := CreatedCount + 1;
        End
        Else
            SkippedCount := SkippedCount + 1;

        { 14. MOD_XL4015_4P_THT (v2.3 hardware-calibrated: 49.5 x 20.4 mm pad pitch, 54 x 24 mm outline) }
        Comp := BeginFootprint(CurrentLib, 'MOD_XL4015_4P_THT', 'XL4015 5A Buck Module 4P THT (49.5x20.4mm)');
        If Comp <> Nil Then
        Begin
            AddThtPad(Comp, '1',  0.0,   0.0, 3.2, 3.2, 1.6, True);
            AddThtPad(Comp, '2',  0.0, -20.4, 3.2, 3.2, 1.6, False);
            AddThtPad(Comp, '3', 49.5,   0.0, 3.2, 3.2, 1.6, False);
            AddThtPad(Comp, '4', 49.5, -20.4, 3.2, 3.2, 1.6, False);
            AddSilkRect(Comp, -2.25, -22.2, 51.75, 1.8, 0.15);
            AddPlusMark(Comp,  2.5, 0.0, 0.45);
            AddPlusMark(Comp, 47.0, 0.0, 0.45);
            LastComp := Comp;
            CreatedCount := CreatedCount + 1;
        End
        Else
            SkippedCount := SkippedCount + 1;

        { 15. MOD_Mini360_4P_THT (legacy v2.2 backward-safe) }
        Comp := BeginFootprint(CurrentLib, 'MOD_Mini360_4P_THT', 'Mini360 5V Buck Module 4P THT (Legacy)');
        If Comp <> Nil Then
        Begin
            AddThtPad(Comp, '1',  0.0,  0.0, 2.0, 2.0, 1.0, True);
            AddThtPad(Comp, '2',  0.0, -8.5, 2.0, 2.0, 1.0, False);
            AddThtPad(Comp, '3', 14.5,  0.0, 2.0, 2.0, 1.0, False);
            AddThtPad(Comp, '4', 14.5, -8.5, 2.0, 2.0, 1.0, False);
            AddSilkRect(Comp, -1.25, -9.75, 15.75, 1.25, 0.15);
            AddPlusMark(Comp,  0.0, 0.9, 0.3);
            AddPlusMark(Comp, 14.5, 0.9, 0.3);
            LastComp := Comp;
            CreatedCount := CreatedCount + 1;
        End
        Else
            SkippedCount := SkippedCount + 1;

        { 16. TERM_1x2_5.08mm_THT (v2.3 12V 2P 5.08mm terminal / direct wire pads) }
        Comp := BeginFootprint(CurrentLib, 'TERM_1x2_5.08mm_THT', 'Terminal / Wire Pads 1x2 5.08mm THT (12V Input)');
        If Comp <> Nil Then
        Begin
            AddThtPad(Comp, '1', 0.0,  0.0, 3.4, 3.4, 1.6, True);
            AddThtPad(Comp, '2', 5.08, 0.0, 3.4, 3.4, 1.6, False);
            AddSilkRect(Comp, -2.54, -4.0, 7.62, 4.0, 0.15);
            AddPlusMark(Comp, 0.0, 2.6, 0.5);
            LastComp := Comp;
            CreatedCount := CreatedCount + 1;
        End
        Else
            SkippedCount := SkippedCount + 1;

        { 17. 1206 (optional SMD passive footprint for high-capacitance MLCC) }
        Comp := BeginFootprint(CurrentLib, '1206', 'SMD 1206 Resistor/Capacitor');
        If Comp <> Nil Then
        Begin
            AddSmdPad(Comp, '1', -1.5, 0.0, 1.4, 1.8);
            AddSmdPad(Comp, '2',  1.5, 0.0, 1.4, 1.8);
            AddSilkRect(Comp, -2.4, -1.1, 2.4, 1.1, 0.15);
            LastComp := Comp;
            CreatedCount := CreatedCount + 1;
        End
        Else
            SkippedCount := SkippedCount + 1;

        If LastComp <> Nil Then
            CurrentLib.CurrentComponent := LastComp;

        CurrentLib.Board.ViewManager_FullUpdate;
    Finally
        PCBServer.PostProcess;
    End;

    Client.SendMessage('PCB:Zoom', 'Action=All', 255, Client.CurrentView);
    ShowMessage('Done! Created ' + IntToStr(CreatedCount) + ' footprints, skipped ' + IntToStr(SkippedCount) + ' existing. Please press Ctrl+S to save AURORA.PcbLib.');
End;
