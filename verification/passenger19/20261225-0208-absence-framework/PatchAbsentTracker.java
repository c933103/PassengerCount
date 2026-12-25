/* Diagnostic-only exact stock Android15/16 system-server transform.
 * Do not use with any other image or production device. */
import com.android.tools.smali.dexlib2.*;
import com.android.tools.smali.dexlib2.dexbacked.*;
import com.android.tools.smali.dexlib2.iface.*;
import com.android.tools.smali.dexlib2.iface.instruction.*;
import com.android.tools.smali.dexlib2.immutable.*;
import com.android.tools.smali.dexlib2.immutable.instruction.*;
import com.android.tools.smali.dexlib2.immutable.reference.*;
import com.android.tools.smali.dexlib2.writer.pool.*;
import java.io.*;
import java.nio.file.*;
import java.security.*;
import java.util.*;
import java.util.zip.*;
public class PatchAbsentTracker {
 static final String AS="Lcom/android/server/am/ActiveServices;", AM="Lcom/android/server/am/ActivityManagerService;", PL="Lcom/android/server/am/ProcessList;", UR="Lcom/android/server/am/UidRecord;", PR="Lcom/android/server/am/ProcessRecord;", TR="Lcom/android/server/AppStateTracker;", STR="Ljava/lang/String;", METHOD="isForegroundServiceAllowedInBackgroundRestricted";
 static String sha(byte[] b)throws Exception{return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(b));}
 static boolean target(Method m){return m.getDefiningClass().equals(AS)&&m.getName().equals(METHOD)&&m.getParameterTypes().equals(List.of("I",STR))&&m.getReturnType().equals("Z");}
 static ImmutableInstruction35c call(Opcode o,int n,int a,int b,int c, String cls,String name,List<String> p,String ret){return new ImmutableInstruction35c(o,n,a,b,c,0,0,new ImmutableMethodReference(cls,name,p,ret));}
 static Method patch(Method m) {
  var old=m.getImplementation(); if(old==null||old.getRegisterCount()!=4||!old.getTryBlocks().isEmpty())throw new IllegalArgumentException("Unexpected target method layout");
  var ops=new ArrayList<Opcode>();int words=0;for(var i:old.getInstructions()){ops.add(i.getOpcode());words+=i.getCodeUnits();}
  if(words!=26||ops.size()!=15||!ops.subList(0,11).equals(List.of(Opcode.IGET_OBJECT,Opcode.IGET_OBJECT,Opcode.INVOKE_VIRTUAL,Opcode.MOVE_RESULT_OBJECT,Opcode.IF_EQZ,Opcode.INVOKE_VIRTUAL,Opcode.MOVE_RESULT_OBJECT,Opcode.IF_EQZ,Opcode.INVOKE_VIRTUAL,Opcode.MOVE_RESULT,Opcode.IF_EQZ)))throw new IllegalArgumentException("Unexpected original instructions");
  // v2=this,v3=uid,v4=package. Local v0 retains process or tracker.
  // Live package process calls exactly the existing decision method unchanged.
  // Missing process uses authoritative package restriction; null tracker fails closed.
  List<Instruction> ins=List.of(
   new ImmutableInstruction22c(Opcode.IGET_OBJECT,0,2,new ImmutableFieldReference(AS,"mAm",AM)),
   new ImmutableInstruction22c(Opcode.IGET_OBJECT,0,0,new ImmutableFieldReference(AM,"mProcessList",PL)),
   call(Opcode.INVOKE_VIRTUAL,2,0,3,0,PL,"getUidRecordLOSP",List.of("I"),UR),
   new ImmutableInstruction11x(Opcode.MOVE_RESULT_OBJECT,0),
   new ImmutableInstruction21t(Opcode.IF_EQZ,0,13),
   call(Opcode.INVOKE_VIRTUAL,2,0,4,0,UR,"getProcessInPackage",List.of(STR),PR),
   new ImmutableInstruction11x(Opcode.MOVE_RESULT_OBJECT,0),
   new ImmutableInstruction21t(Opcode.IF_EQZ,0,7),
   call(Opcode.INVOKE_VIRTUAL,2,2,0,0,AS,METHOD,List.of(PR),"Z"),
   new ImmutableInstruction11x(Opcode.MOVE_RESULT,0),
   new ImmutableInstruction11x(Opcode.RETURN,0),
   call(Opcode.INVOKE_VIRTUAL,1,2,0,0,AS,"getAppStateTracker",List.of(),TR),
   new ImmutableInstruction11x(Opcode.MOVE_RESULT_OBJECT,0),
   new ImmutableInstruction21t(Opcode.IF_EQZ,0,9),
   call(Opcode.INVOKE_INTERFACE,3,0,3,4,TR,"isAppBackgroundRestricted",List.of("I",STR),"Z"),
   new ImmutableInstruction11x(Opcode.MOVE_RESULT,0),
   new ImmutableInstruction22b(Opcode.XOR_INT_LIT8,0,0,1),
   new ImmutableInstruction11x(Opcode.RETURN,0),
   new ImmutableInstruction11n(Opcode.CONST_4,0,0),
   new ImmutableInstruction11x(Opcode.RETURN,0));
  return new ImmutableMethod(m.getDefiningClass(),m.getName(),m.getParameters(),m.getReturnType(),m.getAccessFlags(),m.getAnnotations(),m.getHiddenApiRestrictions(),new ImmutableMethodImplementation(5,ins,List.of(),List.of()));
 }
 public static void main(String[] args)throws Exception {
  if(args.length!=4||!Set.of("candidate","repack").contains(args[3]))throw new IllegalArgumentException("API input.jar output-dex candidate|repack");
  boolean modify=args[3].equals("candidate");
  String expect=switch(args[0]){case "35"->"1d241dbf234d4773e80fc0d0fd137920bb4c5b1d1ce51b3ddf79d1afbc65a6c6";case "36"->"d82d6412c5843131f6992f53021dbcfbd368695bf5fd440edfb2c8a2046a0b5a";default->throw new IllegalArgumentException("unsupported API");};
  Path input=Path.of(args[1]);if(!sha(Files.readAllBytes(input)).equals(expect))throw new IllegalArgumentException("Stock jar hash mismatch");
  try(ZipFile z=new ZipFile(input.toFile())){
   byte[] dex=z.getInputStream(z.getEntry("classes.dex")).readAllBytes();
   var f=DexBackedDexFile.fromInputStream(null,new BufferedInputStream(new ByteArrayInputStream(dex)));
   var pool=new DexPool(f.getOpcodes());int cCount=0,changed=0;
   for(var c:f.getClasses()){
    cCount++;
    if(!c.getType().equals(AS)){pool.internClass(c);continue;}
    var direct=new ArrayList<Method>();var virtual=new ArrayList<Method>();
    for(var m:c.getDirectMethods()){if(target(m)){direct.add(modify?patch(m):m);changed++;}else direct.add(m);}
    for(var m:c.getVirtualMethods()){if(target(m)){virtual.add(modify?patch(m):m);changed++;}else virtual.add(m);}
    pool.internClass(new ImmutableClassDef(c.getType(),c.getAccessFlags(),c.getSuperclass(),c.getInterfaces(),c.getSourceFile(),c.getAnnotations(),c.getStaticFields(),c.getInstanceFields(),direct,virtual));
   }
   if(changed!=1)throw new IllegalStateException("Unexpected target count "+changed);
   Path out=Path.of(args[2]);if(Files.exists(out))throw new IllegalStateException("Output exists");
   var ds=new com.android.tools.smali.dexlib2.writer.io.FileDataStore(out.toFile());try{pool.writeTo(ds);}finally{ds.close();}
   System.out.printf("stock jar %s, original classes.dex %s, classes %d, candidate dex %s, target count %d, mode %s%n",expect,sha(dex),cCount,sha(Files.readAllBytes(out)),changed,args[3]);
  }
 }
}
