package unityra
import ("encoding/binary";"fmt";"os")
func metadataDiagnosis(path string,assembly bool,b []byte)(string,string){
 if !assembly{return "IL2CPP_ASSEMBLY_MISSING","No se encontro GameAssembly.dll regular y accesible."}
 st,e:=safeStat(path)
 if e!=nil{
  if os.IsNotExist(e){return "METADATA_MISSING","No se encontro global-metadata.dat en la ubicacion estandar."}
  return "METADATA_UNREADABLE_OR_UNSAFE","Los metadatos no son accesibles como archivo regular sin redireccion."
 }
 if !st.Mode().IsRegular(){return "METADATA_UNREADABLE_OR_UNSAFE","Los metadatos no son un archivo regular."}
 if len(b)!=8{
  if st.Size()<8{return "METADATA_HEADER_TRUNCATED",fmt.Sprintf("Cabecera de metadatos incompleta; tamano: %d bytes.",st.Size())}
  return "METADATA_READ_FAILED",fmt.Sprintf("No se pudo leer la cabecera; tamano: %d bytes.",st.Size())
 }
 if binary.LittleEndian.Uint32(b[:4])!=0xfab11baf{
  return "METADATA_SIGNATURE_UNSUPPORTED",fmt.Sprintf("Firma no estandar (0x%08X); tamano: %d bytes. No se fuerza un lector incompatible.",binary.LittleEndian.Uint32(b[:4]),st.Size())
 }
 if binary.LittleEndian.Uint32(b[4:])==0{return "METADATA_VERSION_INVALID","La cabecera declara version 0."}
 return "",""
}
