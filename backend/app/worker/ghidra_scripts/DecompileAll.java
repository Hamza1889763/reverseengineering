// Headless Ghidra post-script: decompile every non-thunk, non-external function to pseudo-C,
// and export a function index, defined strings and program info.
//
// analyzeHeadless ... -postScript DecompileAll.java <outDir> [timeoutSecondsPerFunction] [maxFunctions]
//
// Output (all written under <outDir>):
//   functions/<address>_<name>.c   one file per function
//   functions_index.tsv            address, name, size, file, status, caller/callee counts
//   strings.tsv                    defined strings found by analysis
//   program_info.txt               language, compiler, image base, entry points
// Progress lines on stdout: DECOMPILE_TOTAL n / DECOMPILE_PROGRESS i/n / DECOMPILE_DONE ...
//@category Export

import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileOptions;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Data;
import ghidra.program.model.listing.DataIterator;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionManager;
import ghidra.program.model.symbol.SymbolTable;

import java.io.PrintWriter;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.List;
import java.util.Set;

public class DecompileAll extends GhidraScript {

    private static final String HEADER =
        "// Pseudo-C reconstructed by the Ghidra decompiler from machine code.\n" +
        "// Names, types and structure are inferred; this is NOT the original source and will not compile as-is.\n\n";

    private static String clean(String s) {
        return s.replace('\t', ' ').replace('\n', ' ').replace('\r', ' ');
    }

    @Override
    public void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length < 1) {
            throw new IllegalArgumentException("usage: DecompileAll.java <outDir> [timeout] [maxFunctions]");
        }
        Path out = Paths.get(args[0]);
        int timeout = args.length > 1 ? Integer.parseInt(args[1]) : 60;
        int maxFuncs = args.length > 2 ? Integer.parseInt(args[2]) : 20000;
        Files.createDirectories(out.resolve("functions"));

        writeProgramInfo(out);

        DecompInterface ifc = new DecompInterface();
        ifc.setOptions(new DecompileOptions());
        ifc.toggleCCode(true);
        ifc.toggleSyntaxTree(true);
        ifc.setSimplificationStyle("decompile");
        if (!ifc.openProgram(currentProgram)) {
            throw new RuntimeException("Decompiler could not open program: " + ifc.getLastMessage());
        }

        FunctionManager fm = currentProgram.getFunctionManager();
        List<Function> funcs = new ArrayList<>();
        for (Function f : fm.getFunctions(true)) {
            if (!f.isExternal() && !f.isThunk()) {
                funcs.add(f);
            }
        }
        int total = Math.min(funcs.size(), maxFuncs);
        println("DECOMPILE_TOTAL " + total);

        int ok = 0, failed = 0;
        try (PrintWriter idx = new PrintWriter(Files.newBufferedWriter(out.resolve("functions_index.tsv")))) {
            idx.println("address\tname\tsize_bytes\tfile\tstatus\tcallers\tcallees");
            for (int i = 0; i < total; i++) {
                if (monitor.isCancelled()) {
                    break;
                }
                Function f = funcs.get(i);
                String addr = f.getEntryPoint().toString();
                String safe = f.getName().replaceAll("[^A-Za-z0-9_.-]", "_");
                if (safe.length() > 80) {
                    safe = safe.substring(0, 80);
                }
                String file = "functions/" + addr + "_" + safe + ".c";

                StringBuilder sb = new StringBuilder();
                sb.append("// Function:  ").append(f.getName(true)).append('\n');
                sb.append("// Address:   ").append(addr).append('\n');
                sb.append("// Prototype: ").append(f.getPrototypeString(false, true)).append('\n');
                sb.append(HEADER);

                String status;
                DecompileResults res = ifc.decompileFunction(f, timeout, monitor);
                if (res != null && res.decompileCompleted() && res.getDecompiledFunction() != null) {
                    sb.append(res.getDecompiledFunction().getC());
                    status = "ok";
                    ok++;
                } else {
                    sb.append("/* Decompilation failed: ")
                      .append(res == null ? "no result" : clean(String.valueOf(res.getErrorMessage())))
                      .append(" */\n");
                    status = "failed";
                    failed++;
                }
                Files.writeString(out.resolve(file), sb.toString());

                Set<Function> callers = f.getCallingFunctions(monitor);
                Set<Function> callees = f.getCalledFunctions(monitor);
                idx.println(addr + "\t" + clean(f.getName(true)) + "\t" + f.getBody().getNumAddresses() + "\t" +
                            file + "\t" + status + "\t" + callers.size() + "\t" + callees.size());
                if ((i + 1) % 20 == 0 || i + 1 == total) {
                    println("DECOMPILE_PROGRESS " + (i + 1) + "/" + total);
                }
            }
        }
        ifc.dispose();

        int strings = writeStrings(out, 50000);
        println("DECOMPILE_DONE ok=" + ok + " failed=" + failed + " skipped=" + (funcs.size() - total) +
                " strings=" + strings);
    }

    private void writeProgramInfo(Path out) throws Exception {
        try (PrintWriter w = new PrintWriter(Files.newBufferedWriter(out.resolve("program_info.txt")))) {
            w.println("name=" + currentProgram.getName());
            w.println("format=" + currentProgram.getExecutableFormat());
            w.println("language=" + currentProgram.getLanguageID());
            w.println("compiler=" + currentProgram.getCompilerSpec().getCompilerSpecID());
            w.println("image_base=" + currentProgram.getImageBase());
            w.println("function_count=" + currentProgram.getFunctionManager().getFunctionCount());
            SymbolTable st = currentProgram.getSymbolTable();
            StringBuilder eps = new StringBuilder();
            int n = 0;
            for (Address a : st.getExternalEntryPointIterator()) {
                if (n++ >= 50) {
                    break;
                }
                Function f = getFunctionAt(a);
                eps.append(n > 1 ? "," : "").append(f != null ? f.getName() : a.toString());
            }
            w.println("entry_points=" + eps);
        }
    }

    private int writeStrings(Path out, int limit) throws Exception {
        int n = 0;
        try (PrintWriter w = new PrintWriter(Files.newBufferedWriter(out.resolve("strings.tsv")))) {
            w.println("address\ttype\tvalue");
            DataIterator it = currentProgram.getListing().getDefinedData(true);
            while (it.hasNext() && n < limit && !monitor.isCancelled()) {
                Data d = it.next();
                if (!d.hasStringValue()) {
                    continue;
                }
                Object v = d.getValue();
                if (v == null) {
                    continue;
                }
                String s = clean(v.toString());
                if (s.length() > 500) {
                    s = s.substring(0, 500) + "...";
                }
                w.println(d.getAddress() + "\t" + d.getDataType().getName() + "\t" + s);
                n++;
            }
        }
        return n;
    }
}
