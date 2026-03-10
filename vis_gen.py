import os
import shutil
import re
import subprocess
import sys

def find_xpr_file():
    # Since we are now INSIDE the project folder (e.g., project/vis_gen/),
    # the primary project file should be in the parent directory.
    parent_dir = os.path.abspath(os.path.join(os.getcwd(), ".."))
    
    # Priority 1: Check parent directory directly
    for file in os.listdir(parent_dir):
        if file.endswith(".xpr"):
            return os.path.abspath(os.path.join(parent_dir, file))
    
    # Priority 2: Check current directory (maybe we ran it here)
    for file in os.listdir(os.getcwd()):
        if file.endswith(".xpr"):
            return os.path.abspath(os.path.join(os.getcwd(), file))
            
    return None

def run_vivado_export(xpr_file):
    print(f"Opening Vivado project: {xpr_file}")
    
    # Create a temporary Tcl script
    # Normalize path for Tcl (forward slashes)
    normalized_xpr = xpr_file.replace('\\', '/')
    tcl_script_path = os.path.join(os.getcwd(), "temp_export.tcl").replace('\\', '/')
    
    tcl_content = f"""
open_project "{normalized_xpr}"
set_property target_simulator Questa [current_project]
launch_simulation -scripts_only
close_project
"""
    with open(tcl_script_path, "w") as f:
        f.write(tcl_content)

    # Try different ways to run vivado
    # On linux, vivado is just "vivado". On windows, it's "vivado.bat"
    commands_to_try = []
    if os.name == 'nt':
        commands_to_try = [
            ["vivado.bat", "-mode", "batch", "-source", tcl_script_path],
            ["vivado", "-mode", "batch", "-source", tcl_script_path]
        ]
    else:
        commands_to_try = [
            ["vivado", "-mode", "batch", "-source", tcl_script_path]
        ]

    success = False
    for cmd in commands_to_try:
        try:
            subprocess.run(cmd, check=True, shell=(os.name == 'nt'))
            success = True
            break
        except (subprocess.CalledProcessError, FileNotFoundError, OSError):
            continue
    
    # Clean up temporary script
    if os.path.exists(tcl_script_path):
        os.remove(tcl_script_path)
        
    # Clean up Vivado-generated log/journal files and .Xil directories
    cleanup_dirs = [os.getcwd(), os.path.dirname(xpr_file)]
    for d in set(cleanup_dirs):
        if not os.path.exists(d): continue
        
        # Remove .Xil directory
        xil_dir = os.path.join(d, ".Xil")
        if os.path.exists(xil_dir):
            try: shutil.rmtree(xil_dir)
            except: pass
            
        # Remove vivado*.log and vivado*.jou
        try:
            for f in os.listdir(d):
                if f.startswith("vivado") and (f.endswith(".log") or f.endswith(".jou")):
                    try: os.remove(os.path.join(d, f))
                    except: pass
        except: pass
    
    if not success:
        print("\nError: 'vivado' command failed.")
        print("Please ensure Vivado is installed and its 'bin' folder is in your System PATH.")
        return False
        
    return True



def process_questa_dir(questa_dir, target_name, mode="live"):
    # mode: "live" or "post"
    parent_dir = os.path.dirname(questa_dir)
    vis_dir = os.path.join(parent_dir, target_name)
    
    # Create target folder if it doesn't exist
    if not os.path.exists(vis_dir):
        os.makedirs(vis_dir)
        print(f"Created directory: {vis_dir}")
    
    # Pre-create 'questa_lib' folder
    lib_dir = os.path.join(vis_dir, "questa_lib")
    if not os.path.exists(lib_dir):
        os.makedirs(lib_dir)
        print(f"  Created library folder: {lib_dir}")

    files = [f for f in os.listdir(questa_dir) if os.path.isfile(os.path.join(questa_dir, f))]
    for filename in files:
        src_path = os.path.join(questa_dir, filename)
        dst_path = os.path.join(vis_dir, filename)
        
        if filename.endswith(".do") or filename.endswith(".bat") or filename.endswith(".sh"):
            with open(src_path, 'r') as f:
                content = f.read()
            
            # Remove bin_path definitions and references from Vivado-generated scripts
            content = re.sub(r'(?i)^set\s+bin_path=.*$\n?', '', content, flags=re.MULTILINE)
            content = re.sub(r'(?i)^bin_path=.*$\n?', '', content, flags=re.MULTILINE)
            content = content.replace('%bin_path%/', '')
            content = content.replace('%bin_path%\\', '')
            content = content.replace('"%bin_path%"/', '')
            content = content.replace('"%bin_path%"\\', '')
            content = content.replace('$bin_path/', '')
            
            # 1. Elaboration: +acc=npr -> mode specific options
            if mode == "live":
                content = content.replace("+acc=npr", "-debug,livesim +designfile")
            else: # post
                content = content.replace("+acc=npr", "-debug +designfile")
            
            # 2. Simulation options (in .do files)
            if "_simulate.do" in filename:
                if mode == "live":
                    # Add -visualizer -qwavedb=+signal to vsim command
                    content = re.sub(r'vsim\s+(.*_opt)', r'vsim \1 -visualizer -qwavedb=+signal', content)
                else: # post
                    # Batch simulation to generate design.bin and qwave.db
                    # vsim ... -c -do "run...; quit -f" -qwavedb=+signal
                    # Note: We keep the .do script mainly for options, but run via command line
                    content = re.sub(r'vsim\s+(.*_opt)', r'vsim \1 -c -do "run 1000ns; quit -f" -qwavedb=+signal', content)
                    # Comment out the RUN command inside the .do file if it exists, to avoid double execution or conflict
                    content = content.replace("\nrun ", "\n#run ")

                # Comment out wave and view commands for Visualizer
                lines_to_comment = [
                    r"do\s+\{.*_wave\.do\}",
                    r"view\s+wave",
                    r"view\s+structure",
                    r"view\s+signals",
                    r"do\s+\{.*\.udo\}"
                ]
                for pattern in lines_to_comment:
                    content = re.sub(f"^({pattern})", r"#\1", content, flags=re.MULTILINE)

            # 3. Conditional quit for ALL .do files
            conditional_quit = "if {![info exists NO_QUIT]} { quit -force }"
            content = content.replace("quit -force", conditional_quit)
            
            # 4. Command replacement in simulate.bat/sh
            if filename in ["simulate.bat", "simulate.sh"]:
                if mode == "live":
                    # Use 'vis' for LiveSim
                    content = content.replace("vsim ", "vis ")
                    content = content.replace("vsim  ", "vis ")
                    content = content.replace("-c ", "")
                else: # post
                    # PostSim uses vsim -c to generate data
                    if "-c" not in content:
                        content = content.replace("vsim", "vsim -c")
                
                # Add NO_QUIT=1 to prevent auto-exit in standalone simulate runs
                content = content.replace('-do "do ', '-do "set NO_QUIT 1; do ')
                
            with open(dst_path, 'w') as f:
                f.write(content)
            print(f"  Processed [{mode}]: {filename}")
        else:
            shutil.copy2(src_path, dst_path)
    
    # 5. Generate cleanup, all-in-one, and viewer scripts
    create_cleanup_scripts(vis_dir)
    create_all_scripts(vis_dir, questa_dir, mode)
    if mode == "post":
        create_visualizer_launcher(vis_dir)
    print(f"  Done processing {target_name}\n")

def create_visualizer_launcher(vis_dir):
    # Windows visualizer.bat
    bat_path = os.path.join(vis_dir, "visualizer.bat")
    # visualizer -designfile design.bin -wavefile qwave.db
    # Simplified as 'vis design.bin qwave.db'
    content = f"@echo off\necho Opening Visualizer with design.bin and qwave.db...\ncall vis design.bin qwave.db -l visualizer.log\n"
    with open(bat_path, 'w') as f:
        f.write(content)

    # Linux visualizer.sh
    sh_path = os.path.join(vis_dir, "visualizer.sh")
    content = "#!/bin/bash\necho \"Opening Visualizer with design.bin and qwave.db...\"\nvis design.bin qwave.db -l visualizer.log\n"
    with open(sh_path, 'w') as f:
        f.write(content)
    try:
        os.chmod(sh_path, 0o755)
    except:
        pass

def create_all_scripts(vis_dir, questa_dir, mode):
    # Find the .do files for compile, elaborate, simulate
    do_files = [f for f in os.listdir(questa_dir) if f.endswith(".do")]
    compile_do = next((f for f in do_files if "_compile.do" in f), None)
    elaborate_do = next((f for f in do_files if "_elaborate.do" in f), None)
    simulate_do = next((f for f in do_files if "_simulate.do" in f), None)

    if not (compile_do and elaborate_do and simulate_do):
        return

    exe_base = "vis" if mode == "live" else "vsim"
    exe_cmd = exe_base
    if mode == "post":
        exe_cmd += " -c" # Post mode uses batch
    
    # Windows all.bat
    all_bat_path = os.path.join(vis_dir, "all.bat")
    launch_viewer = "\ncall visualizer.bat" if mode == "post" else ""
    all_bat_content = f"""@echo off
echo Running full simulation flow ({mode} mode: Compile, Elaborate, Simulate)...
call {exe_cmd} -do "set NO_QUIT 1; do {{{compile_do}}}; do {{{elaborate_do}}}; do {{{simulate_do}}}" -l all_sim.log{launch_viewer}
pause
"""
    with open(all_bat_path, 'w') as f:
        f.write(all_bat_content)

    # Linux all.sh
    all_sh_path = os.path.join(vis_dir, "all.sh")
    launch_viewer_sh = "\n./visualizer.sh" if mode == "post" else ""
    # For now, just assume tools are in PATH on Linux unless someone requests more complex pathing
    exe_linux = "vis" if mode == "live" else "vsim -c"
    all_sh_content = f"""#!/bin/bash
echo "Running full simulation flow ({mode} mode: Compile, Elaborate, Simulate)..."
{exe_linux} -do "set NO_QUIT 1; do {{{compile_do}}}; do {{{elaborate_do}}}; do {{{simulate_do}}}" -l all_sim.log{launch_viewer_sh}
"""
    with open(all_sh_path, 'w') as f:
        f.write(all_sh_content)
    try:
        os.chmod(all_sh_path, 0o755)
    except:
        pass

def create_cleanup_scripts(vis_dir):
    # Windows clean.bat
    clean_bat_path = os.path.join(vis_dir, "clean.bat")
    clean_bat_content = """@echo off
set FILES_TO_DELETE=*.log design.bin qwave.db
set DIRS_TO_DELETE=.visualizer msim

echo Cleaning simulation artifacts...
for %%f in (%FILES_TO_DELETE%) do (
    if exist "%%f" (
        del /f /q "%%f"
        echo   Deleted file: %%f
    )
)
for %%d in (%DIRS_TO_DELETE%) do (
    if exist "%%d" (
        rd /s /q "%%d"
        echo   Deleted directory: %%d
    )
)

:: Clean contents of questa_lib but keep the directory itself to prevent vlib errors
if exist "questa_lib" (
    echo   Cleaning contents of questa_lib...
    del /f /q "questa_lib\\*" 2>nul
    for /d %%p in ("questa_lib\\*") do rd /s /q "%%p"
)

echo Cleanup complete.
pause
"""
    with open(clean_bat_path, 'w') as f:
        f.write(clean_bat_content)

    # Linux clean.sh
    clean_sh_path = os.path.join(vis_dir, "clean.sh")
    clean_sh_content = """#!/bin/bash
FILES_TO_DELETE="*.log design.bin qwave.db"
DIRS_TO_DELETE=".visualizer msim"

echo "Cleaning simulation artifacts..."
for f in $FILES_TO_DELETE; do
    if [ -f "$f" ]; then
        rm -f "$f"
        echo "  Deleted file: $f"
    fi
done
for d in $DIRS_TO_DELETE; do
    if [ -d "$d" ]; then
        rm -rf "$d"
        echo "  Deleted directory: $d"
    fi
done

# Clean contents of questa_lib but keep the directory itself
if [ -d "questa_lib" ]; then
    echo "  Cleaning contents of questa_lib..."
    rm -rf questa_lib/*
fi

echo "Cleanup complete."
"""
    with open(clean_sh_path, 'w') as f:
        f.write(clean_sh_content)
    # Make shell script executable
    try:
        os.chmod(clean_sh_path, 0o755)
    except:
        pass

def create_qrun_cleanup_scripts(vis_dir):
    # Windows clean.bat
    clean_bat_path = os.path.join(vis_dir, "clean.bat")
    clean_bat_content = f"""@echo off
echo Cleaning qrun artifacts...
call qrun.exe -clean 2>nul
set FILES_TO_DELETE=*.log *.db *.bin *.ucdb *.wlf
set DIRS_TO_DELETE=work .visualizer .qsim visualizer* qsim* vislog qrun.out
for %%f in (%FILES_TO_DELETE%) do (
    if exist "%%f" del /f /q "%%f"
)
for %%d in (%DIRS_TO_DELETE%) do (
    if exist "%%d" rd /s /q "%%d" 2>nul
)

:: Clean contents of questa_lib but keep the directory itself to prevent errors
if exist "questa_lib" (
    echo   Cleaning contents of questa_lib...
    del /f /q "questa_lib\\*" 2>nul
    for /d %%p in ("questa_lib\\*") do rd /s /q "%%p"
)

echo Cleanup complete.
pause
"""
    with open(clean_bat_path, 'w') as f:
        f.write(clean_bat_content)

    # Linux clean.sh
    clean_sh_path = os.path.join(vis_dir, "clean.sh")
    clean_sh_content = """#!/bin/bash
echo "Cleaning qrun artifacts..."
qrun -clean 2>/dev/null
rm -rf work *.log *.db *.bin *.ucdb *.wlf .visualizer .qsim visualizer* qsim* vislog qrun.out

# Clean contents of questa_lib but keep the directory itself
if [ -d "questa_lib" ]; then
    echo "  Cleaning contents of questa_lib..."
    rm -rf questa_lib/*
fi

echo "Cleanup complete."
"""
    with open(clean_sh_path, 'w') as f:
        f.write(clean_sh_content)
    try:
        os.chmod(clean_sh_path, 0o755)
    except:
        pass

def process_questa_1step_dir(questa_dir, target_name, mode="live"):
    # mode = "live", "post", "classic"
    parent_dir = os.path.dirname(questa_dir)
    vis_dir = os.path.join(parent_dir, target_name)
    
    if not os.path.exists(vis_dir):
        os.makedirs(vis_dir)
        print(f"Created directory: {vis_dir}")
        
    do_files = [f for f in os.listdir(questa_dir) if f.endswith(".do")]
    compile_do = next((f for f in do_files if "_compile.do" in f), None)
    elaborate_do = next((f for f in do_files if "_elaborate.do" in f), None)
    simulate_do = next((f for f in do_files if "_simulate.do" in f), None)
    
    if not (compile_do and elaborate_do and simulate_do):
        print(f"  Missing .do files in {questa_dir}, skipping 1-step generation.")
        return

    # Copy raw assets (ex. glbl.v, modelsim.ini)
    # Also copy all .do files that are NOT the primary ones we are transforming
    files = [f for f in os.listdir(questa_dir) if os.path.isfile(os.path.join(questa_dir, f))]
    primary_dos = [compile_do, elaborate_do, simulate_do]
    for filename in files:
        src_path = os.path.join(questa_dir, filename)
        dst_path = os.path.join(vis_dir, filename)
        if filename in primary_dos:
            continue
        if not (filename.endswith(".bat") or filename.endswith(".sh")):
            # This will now include any .do filed NOT in primary_dos (like wave.do, udo, etc.)
            shutil.copy2(src_path, dst_path)
            
    compile_path = os.path.join(questa_dir, compile_do)
    elaborate_path = os.path.join(questa_dir, elaborate_do)
    simulate_path = os.path.join(questa_dir, simulate_do)
    
    # 1. Create qrun.f
    qrun_f_path = os.path.join(vis_dir, "qrun.f")
    qrun_content = []
    
    with open(compile_path, 'r') as f:
        compile_lines = f.readlines()
        
    lib_dict = {} # "work_name": ["file1", "+incdir+...", "-sv", ...]
    current_work = "work"
    
    # Parse compile lines into library groups
    for line in compile_lines:
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        if any(line.startswith(prefix) for prefix in ['vlib', 'vmap', 'if ', 'quit ', 'set ']):
            continue
            
        if line.endswith('\\'):
            line = line[:-1].strip()
            
        # Determine the target library for this command
        work_match = re.search(r'-work\s+(\w+)', line)
        if work_match:
            current_work = work_match.group(1)
        else:
            # Default to xil_defaultlib if not specified but looks like a compile command
            if line.startswith('vlog ') or line.startswith('vcom '):
                current_work = "xil_defaultlib"
                
        if current_work not in lib_dict:
            lib_dict[current_work] = []
            
        # Clean up the command and extract arguments/files
        clean_line = line
        if clean_line.startswith('vlog '):
            clean_line = clean_line.replace('vlog ', '', 1).strip()
        elif clean_line.startswith('vcom '):
            clean_line = clean_line.replace('vcom ', '', 1).strip()
            
        # Remove Vivado-specific compilation flags that serve no purpose or cause warnings in qrun
        clean_line = re.sub(r'-incr\s*', '', clean_line)
        
        # Remove -work <name> flag as qrun uses -makelib
        clean_line = re.sub(r'-work\s+\w+\s*', '', clean_line)
        
        if clean_line:
            # Split by spaces but respect quotes for incdirs
            tokens = re.split(r'\s+(?=(?:[^"]*"[^"]*")*[^"]*$)', clean_line)
            i = 0
            while i < len(tokens):
                token = tokens[i].strip()
                if not token:
                    i += 1
                    continue
                if token == '-L' and i + 1 < len(tokens):
                    lib_dict[current_work].append(f"-L {tokens[i+1].strip()}")
                    i += 2
                else:
                    lib_dict[current_work].append(token)
                    i += 1
                    
    # Format the qrun_content using -makelib
    # Standard libraries first (work, msim)
    qrun_content.append("-makelib questa_lib/work:work")
    qrun_content.append("-end")
    qrun_content.append("")
    qrun_content.append("-makelib questa_lib/msim:msim")
    qrun_content.append("-end")
    qrun_content.append("")
    
    # Do NOT append an empty -makelib for xpm, as it overrides the pre-compiled mapping in modelsim.ini
    
    # Then custom libraries found in the compile script
    for lib_name, items in lib_dict.items():
        base_lib_name = lib_name
        qrun_content.append(f"-makelib questa_lib/msim/{lib_name}:{base_lib_name}")
        
        # Deduplicate items maintaining order
        unique_items = []
        for item in items:
            if item not in unique_items:
                unique_items.append(item)
                
        # Separate them out conceptually for formatting
        incdirs = [x for x in unique_items if '+incdir+' in x]
        options = [x for x in unique_items if x.startswith('-') and '+incdir+' not in x]
        files = [x for x in unique_items if not x.startswith('-') and '+incdir+' not in x]
        
        for inc in incdirs:
            # Leave +incdir+ completely intact (including quotes if any)
            qrun_content.append(inc)
            
        if incdirs:
            qrun_content.append("")
            
        for opt in options:
            qrun_content.append(opt)
            
        if options:
            qrun_content.append("")
            
        for file in files:
            qrun_content.append(file)
            
        qrun_content.append("-end")
        qrun_content.append("")
            
    with open(elaborate_path, 'r') as f:
        elaborate_content = f.read()
        
    vopt_match = re.search(r'^vopt\s+(.*)', elaborate_content, re.MULTILINE)
    if vopt_match:
        vopt_args = vopt_match.group(1).strip()
        tokens = vopt_args.split()
        new_tokens = ["-vopt.options"]
        top_modules = []
        i = 0
        while i < len(tokens):
            token = tokens[i]
            if token == '-o':
                i += 2 # Skip '-o tb_wave_gen_opt'
                continue
            elif token == '+acc=npr':
                if mode in ["live", "post"]:
                    # Do not include +acc=npr for live and post qrun modes
                    pass
                else: # classic
                    new_tokens.append(token)
            elif '.' in token and not token.startswith('-') and not token.startswith('+'):
                # Map top module
                if i > 0 and tokens[i-1] in ['-L', '-work', '-suppress']:
                    new_tokens.append(token)
                else: 
                    top_modules.append(f"-top {token}")
            else:
                new_tokens.append(token)
            i += 1
            
        new_tokens.append("-end")
        
        # Add top modules first, then vopt options
        for tm in top_modules:
            qrun_content.append(tm)
            
        qrun_content.append("")
        
        qrun_content.append(" ".join(new_tokens))
        
    with open(qrun_f_path, 'w') as f:
        f.write("\n".join(qrun_content) + "\n")
        
    # 2. Create qrun_simulate.do
    with open(simulate_path, 'r') as f:
        sim_lines = f.readlines()
        
    sim_out = []
    for line in sim_lines:
        line_strip = line.strip()
        if line_strip.startswith('vsim '):
            continue
        if any(line_strip.startswith(prefix) for prefix in ['if ', 'quit ']):
            continue # qrun auto-handles exit
            
        # For ALL modes, comment out GUI specific commands in the .do file
        # because qrun might start the GUI differently or they might fail if files are missing
        if line_strip.startswith("do {") and "_wave.do" in line_strip:
            line = "#" + line
        elif line_strip.startswith("view wave") or line_strip.startswith("view structure") or line_strip.startswith("view signals"):
            line = "#" + line
        elif line_strip.startswith("do {") and ".udo" in line_strip:
            line = "#" + line
            
        if mode == "classic" and line_strip.startswith("run "):
            sim_out.append("#add wave -r /*\n")
            line = "#" + line
            
        sim_out.append(line)
        
    if mode == "post":
        sim_out.append("quit -force\n")
        
    qrun_sim_doc = "qrun_simulate.do"
    with open(os.path.join(vis_dir, qrun_sim_doc), 'w') as f:
        f.writelines(sim_out)
        
    # 3. Create qrun.bat and qrun.sh
    if mode == "live":
        qrun_opts = "-gui -visualizer"
    elif mode == "post":
        qrun_opts = "-debug -visualizer"
    else: # classic
        qrun_opts = "-gui"
        
    qrun_bat_path = os.path.join(vis_dir, "qrun.bat")
    launch_viewer = ""
    
    # 4. Create viewer batch script for postsim mode
    if mode == "post":
        vis_bat = os.path.join(vis_dir, "visualizer.bat")
        with open(vis_bat, 'w') as f:
            f.write(f"@echo off\necho Opening Visualizer for PostSim...\ncall vis design.bin qwave.db -l visualizer.log\n")
            
        vis_sh = os.path.join(vis_dir, "visualizer.sh")
        with open(vis_sh, 'w') as f:
            f.write("#!/bin/bash\necho \"Opening Visualizer for PostSim...\"\nvis design.bin qwave.db -l visualizer.log\n")
        try: os.chmod(vis_sh, 0o755)
        except: pass
        
        launch_viewer = "\ncall visualizer.bat"
        
    # Update qrun_bat_content
    qrun_bat_content = f"""@echo off
echo Running 1-step qrun ({mode} mode)...
call qrun.exe -f qrun.f {qrun_opts} -do {qrun_sim_doc} -l qrun.log{launch_viewer}
pause
"""
    with open(qrun_bat_path, 'w') as f:
        f.write(qrun_bat_content)
        
    qrun_sh_path = os.path.join(vis_dir, "qrun.sh")
    launch_viewer_sh = "\n./visualizer.sh" if mode == "post" else ""
    # Assume linux tools are in PATH
    qrun_sh_content = f"""#!/bin/bash
echo "Running 1-step qrun ({mode} mode)..."
qrun -f qrun.f {qrun_opts} -do {qrun_sim_doc} -l qrun.log{launch_viewer_sh}
"""
    with open(qrun_sh_path, 'w') as f:
        f.write(qrun_sh_content)
        
    try:
        # Note: all_sh_path was a typo in previous version, should be qrun_sh_path
        os.chmod(qrun_sh_path, 0o755)
    except:
        pass

    # 5. Generate clean script
    create_qrun_cleanup_scripts(vis_dir)
    print(f"  Processed [{mode}]: 1-step qrun")

def main():

    xpr_file = find_xpr_file()
    if not xpr_file:
        print("Error: No Vivado project (.xpr) found.")
        sys.exit(1)

    # Step 1: Generate base scripts
    if not run_vivado_export(xpr_file):
        sys.exit(1)

    # Step 2: Transform scripts
    project_root = os.path.dirname(xpr_file)
    print(f"\nSearching for simulation directories in: {project_root}")
    found_any = False
    for root, dirs, files in os.walk(project_root):
        if root.endswith("questa") and (".sim" in root or "sim" in root):
            print(f"Found: {root}")
            
            # Generate Live Mode (3-step)
            process_questa_dir(root, "questa_3step_live", mode="live")
            # Generate Post Mode (3-step)
            process_questa_dir(root, "questa_3step_post", mode="post")
            
            # Generate 1-Step Modes (qrun)
            process_questa_1step_dir(root, "questa_1step_live", mode="live")
            process_questa_1step_dir(root, "questa_1step_post", mode="post")
            process_questa_1step_dir(root, "questa_1step_classic", mode="classic")
            
            found_any = True
            
    if not found_any:
        print("No simulation directories found. Ensure you have run simulation once or 'launch_simulation -generic' in Vivado.")

if __name__ == "__main__":
    main()
