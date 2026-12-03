//go:build !windows && !linux

package unityra

import ("errors";"os")

func gameClosed(string)error{return errors.New("WINDOWS_REQUIRED")}
func lockDeployment(string)(func(),error){return nil,errors.New("PLATFORM_UNSUPPORTED")}

func reparseInfo(os.FileInfo)bool{return false}
