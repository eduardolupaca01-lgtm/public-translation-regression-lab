//go:build !windows
package main

// Windows owns the SoftPAL launcher/worker mutex. Unix tests use in-memory
// fixtures and therefore have no live Windows session to inspect.
func softpalGameActive(root string)bool{return false}

func softpalCacheActive(root string)bool{return false}

func softpalAcquireRestoreGuard(root string)(func(),error){return func(){},nil}
