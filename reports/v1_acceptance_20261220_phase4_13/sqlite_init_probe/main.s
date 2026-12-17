package main
extern "sqlite3:sqlite3_initialize" func sqlite_initialize() int
extern "sqlite3:sqlite3_shutdown" func sqlite_shutdown() int
extern "sqlite3:sqlite3_libversion_number" func sqlite_version() int
func main() int {
    if sqlite_version() < 3000000 { return 1 }
    if sqlite_initialize() != 0 { return 2 }
    if sqlite_shutdown() != 0 { return 3 }
    return 0
}
