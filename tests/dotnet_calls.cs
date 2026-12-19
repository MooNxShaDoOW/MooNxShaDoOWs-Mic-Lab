using System; using System.Reflection; using System.Collections.Generic; using System.Linq;
class P { static void Main(string[] a) {
  var asm = Assembly.LoadFrom(a[0]); var seen = new SortedSet<string>();
  var ops = new Dictionary<short, System.Reflection.Emit.OpCode>();
  foreach (var f in typeof(System.Reflection.Emit.OpCodes).GetFields()) { var o=(System.Reflection.Emit.OpCode)f.GetValue(null); ops[o.Value]=o; }
  foreach (var t in asm.GetTypes()) foreach (var m in t.GetMethods(BindingFlags.Public|BindingFlags.NonPublic|BindingFlags.Instance|BindingFlags.Static|BindingFlags.DeclaredOnly).Cast<MethodBase>().Concat(t.GetConstructors(BindingFlags.Public|BindingFlags.NonPublic|BindingFlags.Instance|BindingFlags.Static))) {
    var body = m.GetMethodBody(); if (body==null) continue; var il = body.GetILAsByteArray(); int i=0;
    while (i<il.Length) { short v = il[i]; if (v==0xFE) { v=(short)(0xFE00|il[i+1]); i+=2; } else i++;
      var op = ops[v]; int sz = op.OperandType==System.Reflection.Emit.OperandType.InlineNone?0:
        op.OperandType==System.Reflection.Emit.OperandType.ShortInlineBrTarget||op.OperandType==System.Reflection.Emit.OperandType.ShortInlineI||op.OperandType==System.Reflection.Emit.OperandType.ShortInlineVar?1:
        op.OperandType==System.Reflection.Emit.OperandType.InlineVar?2: op.OperandType==System.Reflection.Emit.OperandType.InlineI8||op.OperandType==System.Reflection.Emit.OperandType.InlineR?8:
        op.OperandType==System.Reflection.Emit.OperandType.InlineSwitch?4+4*BitConverter.ToInt32(il,i):4;
      if (op.OperandType==System.Reflection.Emit.OperandType.InlineMethod) { try { var r = m.Module.ResolveMethod(BitConverter.ToInt32(il,i), t.IsGenericType?t.GetGenericArguments():null, m.IsGenericMethod?m.GetGenericArguments():null);
          if (r.DeclaringType.Assembly!=asm) seen.Add(r.DeclaringType.FullName.Split('`')[0]+"::"+r.Name+"("+string.Join(",",r.GetParameters().Select(p=>p.ParameterType.Name))+")"); } catch(Exception e){ seen.Add("?? "+e.Message);} }
      i+=sz; } }
  foreach (var s in seen) Console.WriteLine(s); } }
