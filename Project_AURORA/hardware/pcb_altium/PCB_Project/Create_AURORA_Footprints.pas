{ Project AURORA v3.0 Carrier Board - AD26 Footprint & Embedded 3D STEP Generator }
{ Generates all 13 v3.0 footprints WITH embedded AP214 3D STEP models (press '3' in AD26 to view / export STEP!) }
{ Usage: Open AURORA.PcbLib, then File -> Run Script -> CreateAURORAFootprints -> Ctrl+S }

Function BeginFootprint(Lib : IPCB_Library; CompName : String; CompDesc : String) : IPCB_LibComponent;
Var Comp : IPCB_LibComponent;
Begin
    If Lib.GetComponentByName(CompName) <> Nil Then Begin Result := Nil; Exit; End;
    Comp := PCBServer.CreatePCBLibComp;
    Comp.Name := CompName;
    Comp.Description := CompDesc;
    Lib.RegisterComponent(Comp);
    Result := Comp;
End;

Procedure AddSmdPad(Comp : IPCB_LibComponent; PadName : String; Xmm, Ymm, Wmm, Hmm : Double);
Var Pad : IPCB_Pad;
Begin
    Pad := PCBServer.PCBObjectFactory(ePadObject, eNoDimension, eCreate_Default);
    Pad.Name := PadName; Pad.X := MMsToCoord(Xmm); Pad.Y := MMsToCoord(Ymm);
    Pad.Mode := ePadMode_Simple; Pad.TopShape := eRectangular;
    Pad.TopXSize := MMsToCoord(Wmm); Pad.TopYSize := MMsToCoord(Hmm);
    Pad.HoleSize := 0; Pad.Layer := eTopLayer;
    Comp.AddPCBObject(Pad);
End;

Procedure AddThtPad(Comp : IPCB_LibComponent; PadName : String; Xmm, Ymm, Wmm, Hmm, Holemm : Double; IsRect : Boolean);
Var Pad : IPCB_Pad;
Begin
    Pad := PCBServer.PCBObjectFactory(ePadObject, eNoDimension, eCreate_Default);
    Pad.Name := PadName; Pad.X := MMsToCoord(Xmm); Pad.Y := MMsToCoord(Ymm);
    Pad.Mode := ePadMode_Simple;
    If IsRect Then Pad.TopShape := eRectangular Else Pad.TopShape := eRounded;
    Pad.TopXSize := MMsToCoord(Wmm); Pad.TopYSize := MMsToCoord(Hmm);
    Pad.HoleSize := MMsToCoord(Holemm); Pad.Plated := True; Pad.Layer := eMultiLayer;
    Comp.AddPCBObject(Pad);
End;

Procedure AddSilkLine(Comp : IPCB_LibComponent; X1mm, Y1mm, X2mm, Y2mm, Wmm : Double);
Var Track : IPCB_Track;
Begin
    Track := PCBServer.PCBObjectFactory(eTrackObject, eNoDimension, eCreate_Default);
    Track.X1 := MMsToCoord(X1mm); Track.Y1 := MMsToCoord(Y1mm);
    Track.X2 := MMsToCoord(X2mm); Track.Y2 := MMsToCoord(Y2mm);
    Track.Width := MMsToCoord(Wmm); Track.Layer := eTopOverlay;
    Comp.AddPCBObject(Track);
End;

Procedure AddSilkCircle(Comp : IPCB_LibComponent; Xcmm, Ycmm, Rmm, Wmm : Double);
Var Arc : IPCB_Arc;
Begin
    Arc := PCBServer.PCBObjectFactory(eArcObject, eNoDimension, eCreate_Default);
    Arc.XCenter := MMsToCoord(Xcmm); Arc.YCenter := MMsToCoord(Ycmm);
    Arc.Radius := MMsToCoord(Rmm); Arc.LineWidth := MMsToCoord(Wmm);
    Arc.StartAngle := 0; Arc.EndAngle := 360; Arc.Layer := eTopOverlay;
    Comp.AddPCBObject(Arc);
End;

Procedure Add3DStep(Comp : IPCB_LibComponent; StepPath : String);
Var
    Body  : IPCB_ComponentBody;
    Model : IPCB_Model;
Begin
    If Not FileExists(StepPath) Then Exit;
    Body := PCBServer.PCBObjectFactory(eComponentBodyObject, eNoDimension, eCreate_Default);
    If Body = Nil Then Exit;
    Model := Body.ModelFactory_FromFilename(StepPath, False);
    If Model <> Nil Then Begin
        Body.Layer := eMechanical13;
        Body.Model := Model;
        Body.SetState_FromModel;
        Comp.AddPCBObject(Body);
    End;
End;

Procedure CreateAURORAFootprints;
Var CurrentLib : IPCB_Library; Comp, LastComp : IPCB_LibComponent; CreatedCount, SkippedCount : Integer;
Begin
    If PCBServer = Nil Then Begin ShowError('PCB Server unavailable.'); Exit; End;
    CurrentLib := PCBServer.GetCurrentPCBLibrary;
    If CurrentLib = Nil Then Begin ShowError('Please open and focus AURORA.PcbLib first.'); Exit; End;
    CreatedCount := 0; SkippedCount := 0; LastComp := Nil;
    PCBServer.PreProcess;
    Try
        { Footprint: 0805 }
        Comp := BeginFootprint(CurrentLib, '0805', 'SMD 0805 Resistor/Capacitor (Hand-Solder & SMT)');
        If Comp <> Nil Then Begin
            AddSmdPad(Comp, '1', -1.000, 0.000, 1.200, 1.400);
            AddSmdPad(Comp, '2', 1.000, 0.000, 1.200, 1.400);
            AddSilkLine(Comp, -0.400, 0.950, 0.400, 0.950, 0.15);
            AddSilkLine(Comp, -0.400, -0.950, 0.400, -0.950, 0.15);
            AddSilkLine(Comp, -1.800, -0.950, -1.800, 0.950, 0.15);
            AddSilkLine(Comp, -1.800, 0.950, -1.200, 0.950, 0.15);
            AddSilkLine(Comp, -1.800, -0.950, -1.200, -0.950, 0.15);
            AddSilkLine(Comp, 1.800, -0.950, 1.800, 0.950, 0.15);
            AddSilkLine(Comp, 1.200, 0.950, 1.800, 0.950, 0.15);
            AddSilkLine(Comp, 1.200, -0.950, 1.800, -0.950, 0.15);
            Add3DStep(Comp, 'D:\Desktop\phoneholder_project\Project_AURORA\hardware\pcb_altium\PCB_Project\3D_Models\0805.step');
            LastComp := Comp; CreatedCount := CreatedCount + 1;
        End Else SkippedCount := SkippedCount + 1;

        { Footprint: 0805_LED }
        Comp := BeginFootprint(CurrentLib, '0805_LED', 'SMD 0805 LED (A=Anode, K=Cathode)');
        If Comp <> Nil Then Begin
            AddSmdPad(Comp, 'A', -1.000, 0.000, 1.200, 1.400);
            AddSmdPad(Comp, 'K', 1.000, 0.000, 1.200, 1.400);
            AddSilkLine(Comp, -0.400, 0.950, 0.400, 0.950, 0.15);
            AddSilkLine(Comp, -0.400, -0.950, 0.400, -0.950, 0.15);
            AddSilkLine(Comp, 1.850, -0.900, 1.850, 0.900, 0.15);
            AddSilkLine(Comp, -2.450, 0.000, -1.750, 0.000, 0.15);
            AddSilkLine(Comp, -2.100, -0.350, -2.100, 0.350, 0.15);
            Add3DStep(Comp, 'D:\Desktop\phoneholder_project\Project_AURORA\hardware\pcb_altium\PCB_Project\3D_Models\0805_LED.step');
            LastComp := Comp; CreatedCount := CreatedCount + 1;
        End Else SkippedCount := SkippedCount + 1;

        { Footprint: DO-214AC(SMA) }
        Comp := BeginFootprint(CurrentLib, 'DO-214AC(SMA)', 'SMD DO-214AC SMA Schottky Diode (A=Anode, K=Cathode)');
        If Comp <> Nil Then Begin
            AddSmdPad(Comp, 'A', -2.000, 0.000, 2.000, 1.800);
            AddSmdPad(Comp, 'K', 2.000, 0.000, 2.000, 1.800);
            AddSilkLine(Comp, -3.200, -1.400, 3.200, -1.400, 0.15);
            AddSilkLine(Comp, 3.200, -1.400, 3.200, 1.400, 0.15);
            AddSilkLine(Comp, 3.200, 1.400, -3.200, 1.400, 0.15);
            AddSilkLine(Comp, -3.200, 1.400, -3.200, -1.400, 0.15);
            AddSilkLine(Comp, 3.150, -1.400, 3.150, 1.400, 0.15);
            AddSilkLine(Comp, 3.500, -1.400, 3.500, 1.400, 0.15);
            Add3DStep(Comp, 'D:\Desktop\phoneholder_project\Project_AURORA\hardware\pcb_altium\PCB_Project\3D_Models\DO-214AC_SMA.step');
            LastComp := Comp; CreatedCount := CreatedCount + 1;
        End Else SkippedCount := SkippedCount + 1;

        { Footprint: SOT-23-6 }
        Comp := BeginFootprint(CurrentLib, 'SOT-23-6', 'TI DDC SOT-23-6 / TSOT-23-6 (TPS563201DDCR, 0.95mm pitch, 0.45mm gap)');
        If Comp <> Nil Then Begin
            AddSmdPad(Comp, '1', -1.300, 0.950, 1.100, 0.500);
            AddSmdPad(Comp, '2', -1.300, 0.000, 1.100, 0.500);
            AddSmdPad(Comp, '3', -1.300, -0.950, 1.100, 0.500);
            AddSmdPad(Comp, '4', 1.300, -0.950, 1.100, 0.500);
            AddSmdPad(Comp, '5', 1.300, 0.000, 1.100, 0.500);
            AddSmdPad(Comp, '6', 1.300, 0.950, 1.100, 0.500);
            AddSilkLine(Comp, -0.850, 1.550, 0.850, 1.550, 0.15);
            AddSilkLine(Comp, -0.850, -1.550, 0.850, -1.550, 0.15);
            AddSilkCircle(Comp, -1.750, 1.550, 0.200, 0.15);
            Add3DStep(Comp, 'D:\Desktop\phoneholder_project\Project_AURORA\hardware\pcb_altium\PCB_Project\3D_Models\SOT-23-6.step');
            LastComp := Comp; CreatedCount := CreatedCount + 1;
        End Else SkippedCount := SkippedCount + 1;

        { Footprint: IND_SMD_5x5 }
        Comp := BeginFootprint(CurrentLib, 'IND_SMD_5x5', 'Shielded Power Inductor 5.4x5.2x3.0mm (Sunlord MWSA0503S-100MT, C408412)');
        If Comp <> Nil Then Begin
            AddSmdPad(Comp, '1', -2.100, 0.000, 1.600, 2.600);
            AddSmdPad(Comp, '2', 2.100, 0.000, 1.600, 2.600);
            AddSilkLine(Comp, -2.850, -2.750, 2.850, -2.750, 0.15);
            AddSilkLine(Comp, 2.850, -2.750, 2.850, 2.750, 0.15);
            AddSilkLine(Comp, 2.850, 2.750, -2.850, 2.750, 0.15);
            AddSilkLine(Comp, -2.850, 2.750, -2.850, -2.750, 0.15);
            Add3DStep(Comp, 'D:\Desktop\phoneholder_project\Project_AURORA\hardware\pcb_altium\PCB_Project\3D_Models\IND_SMD_5x5.step');
            LastComp := Comp; CreatedCount := CreatedCount + 1;
        End Else SkippedCount := SkippedCount + 1;

        { Footprint: CAP_ELEC_D10_P5_THT }
        Comp := BeginFootprint(CurrentLib, 'CAP_ELEC_D10_P5_THT', 'Electrolytic Cap 1000uF/16V D10x16mm P5.0mm THT');
        If Comp <> Nil Then Begin
            AddThtPad(Comp, '1', -2.500, 0.000, 2.000, 2.000, 1.000, True);
            AddThtPad(Comp, '2', 2.500, 0.000, 2.000, 2.000, 1.000, False);
            AddSilkCircle(Comp, 0.000, 0.000, 5.200, 0.15);
            AddSilkLine(Comp, -4.250, 2.000, -3.350, 2.000, 0.15);
            AddSilkLine(Comp, -3.800, 1.550, -3.800, 2.450, 0.15);
            Add3DStep(Comp, 'D:\Desktop\phoneholder_project\Project_AURORA\hardware\pcb_altium\PCB_Project\3D_Models\CAP_ELEC_D10_P5_THT.step');
            LastComp := Comp; CreatedCount := CreatedCount + 1;
        End Else SkippedCount := SkippedCount + 1;

        { Footprint: DC-005_THT }
        Comp := BeginFootprint(CurrentLib, 'DC-005_THT', 'DC-005 5.5x2.1mm Right-Angle Barrel Jack THT (C431533 / C720557)');
        If Comp <> Nil Then Begin
            AddThtPad(Comp, '1', 0.000, 0.000, 3.400, 3.400, 2.200, True);
            AddThtPad(Comp, '2', 0.000, -6.000, 3.400, 3.400, 2.200, False);
            AddThtPad(Comp, '3', 4.700, -3.000, 3.400, 3.400, 2.200, False);
            AddSilkLine(Comp, -4.500, -11.500, 4.500, -11.500, 0.15);
            AddSilkLine(Comp, 4.500, -11.500, 4.500, 3.000, 0.15);
            AddSilkLine(Comp, 4.500, 3.000, -4.500, 3.000, 0.15);
            AddSilkLine(Comp, -4.500, 3.000, -4.500, -11.500, 0.15);
            Add3DStep(Comp, 'D:\Desktop\phoneholder_project\Project_AURORA\hardware\pcb_altium\PCB_Project\3D_Models\DC-005_THT.step');
            LastComp := Comp; CreatedCount := CreatedCount + 1;
        End Else SkippedCount := SkippedCount + 1;

        { Footprint: TERM_1x2_5.08mm_THT }
        Comp := BeginFootprint(CurrentLib, 'TERM_1x2_5.08mm_THT', '12V Direct Wire Solder Pads 1x2 5.08mm THT (Bare PTH, no plastic block)');
        If Comp <> Nil Then Begin
            AddThtPad(Comp, '1', 0.000, 0.000, 3.400, 3.400, 1.600, True);
            AddThtPad(Comp, '2', 5.080, 0.000, 3.400, 3.400, 1.600, False);
            AddSilkLine(Comp, -2.540, -4.000, 7.620, -4.000, 0.15);
            AddSilkLine(Comp, 7.620, -4.000, 7.620, 4.000, 0.15);
            AddSilkLine(Comp, 7.620, 4.000, -2.540, 4.000, 0.15);
            AddSilkLine(Comp, -2.540, 4.000, -2.540, -4.000, 0.15);
            AddSilkLine(Comp, -0.500, 2.600, 0.500, 2.600, 0.15);
            AddSilkLine(Comp, 0.000, 2.100, 0.000, 3.100, 0.15);
            LastComp := Comp; CreatedCount := CreatedCount + 1;
        End Else SkippedCount := SkippedCount + 1;

        { Footprint: HDR-1x3_2.54mm_THT }
        Comp := BeginFootprint(CurrentLib, 'HDR-1x3_2.54mm_THT', 'Pin Header 1x3 2.54mm Male THT (C2337)');
        If Comp <> Nil Then Begin
            AddThtPad(Comp, '1', 0.000, 0.000, 1.700, 1.700, 1.000, True);
            AddThtPad(Comp, '2', 2.540, 0.000, 1.700, 1.700, 1.000, False);
            AddThtPad(Comp, '3', 5.080, 0.000, 1.700, 1.700, 1.000, False);
            AddSilkLine(Comp, -1.270, -1.400, 6.350, -1.400, 0.15);
            AddSilkLine(Comp, 6.350, -1.400, 6.350, 1.400, 0.15);
            AddSilkLine(Comp, 6.350, 1.400, -1.270, 1.400, 0.15);
            AddSilkLine(Comp, -1.270, 1.400, -1.270, -1.400, 0.15);
            Add3DStep(Comp, 'D:\Desktop\phoneholder_project\Project_AURORA\hardware\pcb_altium\PCB_Project\3D_Models\HDR-1x3_2.54mm_THT.step');
            LastComp := Comp; CreatedCount := CreatedCount + 1;
        End Else SkippedCount := SkippedCount + 1;

        { Footprint: HDR-1x6_2.54mm_THT }
        Comp := BeginFootprint(CurrentLib, 'HDR-1x6_2.54mm_THT', 'Direct-Solder 1x6 2.54mm Bare PTH Pads for DX-BT24 (1.05mm drill, no female socket)');
        If Comp <> Nil Then Begin
            AddThtPad(Comp, '1', 0.000, 0.000, 1.700, 1.700, 1.050, True);
            AddThtPad(Comp, '2', 2.540, 0.000, 1.700, 1.700, 1.050, False);
            AddThtPad(Comp, '3', 5.080, 0.000, 1.700, 1.700, 1.050, False);
            AddThtPad(Comp, '4', 7.620, 0.000, 1.700, 1.700, 1.050, False);
            AddThtPad(Comp, '5', 10.160, 0.000, 1.700, 1.700, 1.050, False);
            AddThtPad(Comp, '6', 12.700, 0.000, 1.700, 1.700, 1.050, False);
            AddSilkLine(Comp, -1.270, -1.400, 13.970, -1.400, 0.15);
            AddSilkLine(Comp, 13.970, -1.400, 13.970, 1.400, 0.15);
            AddSilkLine(Comp, 13.970, 1.400, -1.270, 1.400, 0.15);
            AddSilkLine(Comp, -1.270, 1.400, -1.270, -1.400, 0.15);
            LastComp := Comp; CreatedCount := CreatedCount + 1;
        End Else SkippedCount := SkippedCount + 1;

        { Footprint: HDR-1x19_2.54mm_THT }
        Comp := BeginFootprint(CurrentLib, 'HDR-1x19_2.54mm_THT', 'Direct-Solder 1x19 2.54mm Bare PTH Pads for STM32F401 19P (1.05mm drill, no female socket)');
        If Comp <> Nil Then Begin
            AddThtPad(Comp, '1', 0.000, 0.000, 1.700, 1.700, 1.050, True);
            AddThtPad(Comp, '2', 2.540, 0.000, 1.700, 1.700, 1.050, False);
            AddThtPad(Comp, '3', 5.080, 0.000, 1.700, 1.700, 1.050, False);
            AddThtPad(Comp, '4', 7.620, 0.000, 1.700, 1.700, 1.050, False);
            AddThtPad(Comp, '5', 10.160, 0.000, 1.700, 1.700, 1.050, False);
            AddThtPad(Comp, '6', 12.700, 0.000, 1.700, 1.700, 1.050, False);
            AddThtPad(Comp, '7', 15.240, 0.000, 1.700, 1.700, 1.050, False);
            AddThtPad(Comp, '8', 17.780, 0.000, 1.700, 1.700, 1.050, False);
            AddThtPad(Comp, '9', 20.320, 0.000, 1.700, 1.700, 1.050, False);
            AddThtPad(Comp, '10', 22.860, 0.000, 1.700, 1.700, 1.050, False);
            AddThtPad(Comp, '11', 25.400, 0.000, 1.700, 1.700, 1.050, False);
            AddThtPad(Comp, '12', 27.940, 0.000, 1.700, 1.700, 1.050, False);
            AddThtPad(Comp, '13', 30.480, 0.000, 1.700, 1.700, 1.050, False);
            AddThtPad(Comp, '14', 33.020, 0.000, 1.700, 1.700, 1.050, False);
            AddThtPad(Comp, '15', 35.560, 0.000, 1.700, 1.700, 1.050, False);
            AddThtPad(Comp, '16', 38.100, 0.000, 1.700, 1.700, 1.050, False);
            AddThtPad(Comp, '17', 40.640, 0.000, 1.700, 1.700, 1.050, False);
            AddThtPad(Comp, '18', 43.180, 0.000, 1.700, 1.700, 1.050, False);
            AddThtPad(Comp, '19', 45.720, 0.000, 1.700, 1.700, 1.050, False);
            AddSilkLine(Comp, -1.270, -1.400, 46.990, -1.400, 0.15);
            AddSilkLine(Comp, 46.990, -1.400, 46.990, 1.400, 0.15);
            AddSilkLine(Comp, 46.990, 1.400, -1.270, 1.400, 0.15);
            AddSilkLine(Comp, -1.270, 1.400, -1.270, -1.400, 0.15);
            LastComp := Comp; CreatedCount := CreatedCount + 1;
        End Else SkippedCount := SkippedCount + 1;

        { Footprint: MOD_INA219_6P_TERM_THT }
        Comp := BeginFootprint(CurrentLib, 'MOD_INA219_6P_TERM_THT', 'INA219 Direct-Solder 6P 2.54mm Bare PTH Pads (1.05mm drill, no female socket) + Module Outline');
        If Comp <> Nil Then Begin
            AddThtPad(Comp, '1', 0.000, 0.000, 1.700, 1.700, 1.050, True);
            AddThtPad(Comp, '2', 2.540, 0.000, 1.700, 1.700, 1.050, False);
            AddThtPad(Comp, '3', 5.080, 0.000, 1.700, 1.700, 1.050, False);
            AddThtPad(Comp, '4', 7.620, 0.000, 1.700, 1.700, 1.050, False);
            AddThtPad(Comp, '5', 10.160, 0.000, 1.700, 1.700, 1.050, False);
            AddThtPad(Comp, '6', 12.700, 0.000, 1.700, 1.700, 1.050, False);
            AddSilkLine(Comp, -1.270, -1.400, 13.970, -1.400, 0.15);
            AddSilkLine(Comp, 13.970, -1.400, 13.970, 1.400, 0.15);
            AddSilkLine(Comp, 13.970, 1.400, -1.270, 1.400, 0.15);
            AddSilkLine(Comp, -1.270, 1.400, -1.270, -1.400, 0.15);
            AddSilkLine(Comp, -6.400, -2.500, 19.100, -2.500, 0.15);
            AddSilkLine(Comp, 19.100, -2.500, 19.100, 20.000, 0.15);
            AddSilkLine(Comp, 19.100, 20.000, -6.400, 20.000, 0.15);
            AddSilkLine(Comp, -6.400, 20.000, -6.400, -2.500, 0.15);
            Add3DStep(Comp, 'D:\Desktop\phoneholder_project\Project_AURORA\hardware\pcb_altium\PCB_Project\3D_Models\MOD_INA219_6P_TERM_THT.step');
            LastComp := Comp; CreatedCount := CreatedCount + 1;
        End Else SkippedCount := SkippedCount + 1;

        { Footprint: MOD_XL4015_4P_THT }
        Comp := BeginFootprint(CurrentLib, 'MOD_XL4015_4P_THT', 'XL4015 5A Buck Module 4P THT (49.5x20.4mm calibrated pitch, 54x24mm body)');
        If Comp <> Nil Then Begin
            AddThtPad(Comp, '1', 0.000, 0.000, 3.200, 3.200, 1.600, True);
            AddThtPad(Comp, '2', 0.000, -20.400, 3.200, 3.200, 1.600, False);
            AddThtPad(Comp, '3', 49.500, 0.000, 3.200, 3.200, 1.600, False);
            AddThtPad(Comp, '4', 49.500, -20.400, 3.200, 3.200, 1.600, False);
            AddSilkLine(Comp, -2.250, -22.200, 51.750, -22.200, 0.15);
            AddSilkLine(Comp, 51.750, -22.200, 51.750, 1.800, 0.15);
            AddSilkLine(Comp, 51.750, 1.800, -2.250, 1.800, 0.15);
            AddSilkLine(Comp, -2.250, 1.800, -2.250, -22.200, 0.15);
            AddSilkLine(Comp, 2.050, 0.000, 2.950, 0.000, 0.15);
            AddSilkLine(Comp, 2.500, -0.450, 2.500, 0.450, 0.15);
            AddSilkLine(Comp, 46.550, 0.000, 47.450, 0.000, 0.15);
            AddSilkLine(Comp, 47.000, -0.450, 47.000, 0.450, 0.15);
            Add3DStep(Comp, 'D:\Desktop\phoneholder_project\Project_AURORA\hardware\pcb_altium\PCB_Project\3D_Models\MOD_XL4015_4P_THT.step');
            LastComp := Comp; CreatedCount := CreatedCount + 1;
        End Else SkippedCount := SkippedCount + 1;

        If LastComp <> Nil Then CurrentLib.CurrentComponent := LastComp;
        CurrentLib.Board.ViewManager_FullUpdate;
    Finally
        PCBServer.PostProcess;
    End;
    Client.SendMessage('PCB:Zoom', 'Action=All', 255, Client.CurrentView);
    ShowMessage('AURORA v3.0 Footprints + 3D STEP Models Done! Created ' + IntToStr(CreatedCount) + ', skipped ' + IntToStr(SkippedCount) + '. Press Ctrl+S to save AURORA.PcbLib.');
End;
