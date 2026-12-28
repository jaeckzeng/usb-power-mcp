package main

import (
	"fmt"
	"os"
	"path/filepath"
	"runtime"
	"syscall"
	"unsafe"
)

func launch() error {
	exe, err := os.Executable()
	if err != nil {
		return err
	}
	dir := filepath.Join(filepath.Dir(exe), "runtime")
	if err := os.Chdir(dir); err != nil {
		return err
	}

	// Keep wx and CPython on the startup thread. The window must belong
	// to this executable so Windows can relaunch it without arguments.
	dll, err := syscall.LoadDLL(filepath.Join(dir, "python312.dll"))
	if err != nil {
		return err
	}
	pyMain, err := dll.FindProc("Py_Main")
	if err != nil {
		return err
	}
	script := filepath.Join(dir, "desktop.py")
	args := []string{exe, "-B", "-X", "utf8", script}
	// The local build keeps compiled modules separate from the portable runtime.
	if _, err := os.Stat(script); os.IsNotExist(err) {
		app := filepath.Join(filepath.Dir(exe), "build", "app")
		args = []string{exe, "-B", "-X", "utf8", "-c",
			"import sys,runpy; sys.path.insert(0,sys.argv[1]); runpy.run_module('desktop',run_name='__main__')", app}
	}
	argv := make([]*uint16, len(args)+1)
	for i, arg := range args {
		argv[i], err = syscall.UTF16PtrFromString(arg)
		if err != nil {
			return err
		}
	}
	status, _, _ := pyMain.Call(uintptr(len(args)), uintptr(unsafe.Pointer(&argv[0])))
	runtime.KeepAlive(argv)
	if status != 0 {
		return fmt.Errorf("Py_Main exit code %d", int32(status))
	}
	return nil
}

func main() {
	runtime.LockOSThread()
	if err := launch(); err != nil {
		msg, _ := syscall.UTF16PtrFromString("启动失败。请完整解压并保留 runtime 目录，检查 Visual C++ x64 运行库和 %LOCALAPPDATA%\\USB-Power-MCP\\desktop.log。\n" + err.Error())
		title, _ := syscall.UTF16PtrFromString("USB Power MCP")
		syscall.NewLazyDLL("user32.dll").NewProc("MessageBoxW").Call(0, uintptr(unsafe.Pointer(msg)), uintptr(unsafe.Pointer(title)), 16)
	}
}
