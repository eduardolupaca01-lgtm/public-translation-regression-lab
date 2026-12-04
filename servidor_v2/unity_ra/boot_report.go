package unityra
import ("encoding/json";"fmt";"path/filepath";"regexp")
var bootPhase=regexp.MustCompile(`^[A-Za-z0-9_-]{1,96}$`)
func bootSummary(stage string)string{
 b,e:=readPreparationFile(filepath.Join(stage,"native-boot-v1.json"),4096)
 if e!=nil{return "\r\n[UNITY_RA_BOOT_NOT_OBSERVED] Sin marca de arranque del complemento; revisar el cargador, no solo el inventario."}
 var r struct{Schema string `json:"schema"`; Revision string `json:"revision"`;PID int `json:"pid"`;Ticks int64 `json:"utc_ticks"`;Phase string `json:"phase"`}
 if json.Unmarshal(b,&r)!=nil||r.Schema!="unity-ra-boot-v1"||r.Revision!="0.8.10"||r.PID<=0||r.Ticks<=0||!bootPhase.MatchString(r.Phase){return "\r\n[UNITY_RA_BOOT_REPORT_INVALID]"}
 return fmt.Sprintf("\r\n[UNITY_RA_BOOT_LAST_REPORT] version: %s | fase: %s | PID del informe: %d",r.Revision,r.Phase,r.PID)
}
