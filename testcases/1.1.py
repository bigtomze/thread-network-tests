from thread_automation import (
    run_command,
    run_ot_ctl,
    get_adb_devices,
    get_docker_containers, # Added to get Docker containers
    setup_leader,
    setup_child,
    run_ping6_test,
    identify_leader_child,
    DEVICE_TYPE_ADB,
    DEVICE_TYPE_BOARD, # Added for Docker containers
)
import time
import re
import os

DATASET_FILE = "leader_dataset.txt"

def setup_thread_network_for_test(leader_device_id, child_device_id):
    """Sets up a Thread network with a leader and a child for a test case."""
    print(f"\n--- Setting up Thread network for test: Leader={leader_device_id}, Child={child_device_id} ---")
    leader_device = {"type": DEVICE_TYPE_ADB, "name": leader_device_id}
    child_device = {"type": DEVICE_TYPE_ADB, "name": child_device_id}

    # Ensure dataset file is clean before setup
    if os.path.exists(DATASET_FILE):
        os.remove(DATASET_FILE)

    if not test_create_thread_network_internal(leader_device_id):
        raise Exception("Failed to set up leader for test.")
    # Pass the full child_device object to internal join function
    if not test_join_thread_network_internal(leader_device_id, child_device): 
        raise Exception("Failed to join child for test.")
    print("--- Thread network setup complete ---")
    return leader_device, child_device

def teardown_thread_network_after_test(leader_device_id, dut2_device_obj=None):
    """Tears down the Thread network after a test case. Can optionally tear down DUT2."""
    print(f"\n--- Tearing down Thread network after test: Leader={leader_device_id} ---")
    test_stop_thread_network(leader_device_id)
    if dut2_device_obj:
        print(f"Stopping Thread on DUT2 ({dut2_device_obj['name']})...")
        try:
            run_ot_ctl("thread stop", dut2_device_obj)
            run_ot_ctl("ifconfig down", dut2_device_obj)
            print(f"Thread stopped on DUT2 ({dut2_device_obj['name']}).")
        except Exception as e:
            print(f"Warning: Failed to stop Thread on DUT2 ({dut2_device_obj['name']}): {e}")

    # Clean up dataset file
    if os.path.exists(DATASET_FILE):
        os.remove(DATASET_FILE)
    print("--- Thread network teardown complete ---")


# Internal versions of create and join that don't print test case headers
def test_create_thread_network_internal(device_id):
    """Internal: Creates a Thread network on the specified DUT."""
    dut_device = {"type": DEVICE_TYPE_ADB, "name": device_id}
    try:
        run_command(f"adb -s {device_id} shell cmd thread_network enable", check=False)
        time.sleep(1)
        run_ot_ctl("factoryreset", dut_device)
        time.sleep(5)
        state_output = run_ot_ctl("state", dut_device)
        if "disabled" not in state_output.lower():
            print(f"DUT state is not 'disabled' after factoryreset: {state_output}")
            return False
        setup_leader(dut_device, dataset_file=DATASET_FILE)
        state_output = run_ot_ctl("state", dut_device)
        if "leader" not in state_output.lower():
            print(f"DUT state is not 'leader': {state_output}")
            return False
        return True
    except Exception as e:
        print(f"Internal Create Thread network failed on device {device_id}: {e}")
        return False

def test_join_thread_network_internal(leader_device_id, child_device_obj):
    """Internal: Joins a Thread network. child_device_obj is the full device dictionary."""
    leader_device = {"type": DEVICE_TYPE_ADB, "name": leader_device_id}
    # child_device_obj is already the full object, no need to recreate
    try:
        if child_device_obj['type'] == DEVICE_TYPE_ADB:
            run_command(f"adb -s {child_device_obj['name']} shell cmd thread_network enable", check=False)
        # For Docker (BOARD) type, thread_network enable might not be applicable or is different.
        # Assuming ot-daemon handles it.

        time.sleep(1)
        run_ot_ctl("factoryreset", child_device_obj)
        time.sleep(5)
        state_output = run_ot_ctl("state", child_device_obj)
        if "disabled" not in state_output.lower():
            print(f"Child state is not 'disabled' after factoryreset: {state_output}")
            return False
        setup_child(child_device_obj, dataset_file=DATASET_FILE)
        state_output = run_ot_ctl("state", child_device_obj)
        if "router" not in state_output.lower() and "child" not in state_output.lower():
            print(f"Child DUT state is not 'router' or 'child': {state_output}")
            return False
        ping_summary = run_ping6_test(child_device_obj, leader_device)
        if ping_summary.get('loss') and float(ping_summary['loss']) > 0:
            print(f"Ping test failed: {ping_summary['loss']}% packet loss.")
            return False
        return True
    except Exception as e:
        print(f"Internal Join Thread network failed on devices {leader_device_id} (Leader) and {child_device_obj['name']} (Child): {e}")
        return False


def test_create_thread_network(device_id):
    """Automates test case 1.1.1: Create a Thread network on the specified DUT."""
    print(f"\n--- Running Test Case 1.1.1: Create a Thread network on {device_id} ---")
    dut_device = {"type": DEVICE_TYPE_ADB, "name": device_id}

    try:
        if not test_create_thread_network_internal(device_id):
            raise Exception("Internal create thread network failed.")
        
        # Additional verifications from original test case
        print("\nVerification (from test case 1.1.1):")
        state_output = run_ot_ctl("state", dut_device)
        if "leader" not in state_output.lower():
            raise Exception(f"DUT state is not 'leader': {state_output}")
        dataset_hex = run_ot_ctl("dataset active -x", dut_device)
        if not re.match(r'^[0-9a-fA-F]+$', dataset_hex):
            raise Exception(f"Invalid dataset hex format: {dataset_hex}")
        ipaddr_output = run_ot_ctl("ipaddr", dut_device)
        # Assuming setup_leader printed the MLEID, re-extract it for comparison if needed
        leader_ip = run_ot_ctl("ipaddr mleid", dut_device)
        if leader_ip not in ipaddr_output:
            print(f"Warning: MLEID IP ({leader_ip}) not explicitly found in general ipaddr output.")

        print(f"\nTest Case 1.1.1 PASSED on device {device_id}")
        return True
    except Exception as e:
        print(f"\nTest Case 1.1.1 FAILED on device {device_id}: {e}")
        return False

def test_join_thread_network(leader_device_id, child_device_id):
    """Automates test case 1.1.2: Join a Thread network."""
    print(f"\n--- Running Test Case 1.1.2: Join a Thread network ---")
    leader_device = {"type": DEVICE_TYPE_ADB, "name": leader_device_id}
    child_device = {"type": DEVICE_TYPE_ADB, "name": child_device_id}

    try:
        if not test_join_thread_network_internal(leader_device_id, child_device):
            raise Exception("Internal join thread network failed.")

        # Additional verifications from original test case
        print("\nVerification (from test case 1.1.2):")
        state_output = run_ot_ctl("state", child_device)
        if "router" not in state_output.lower() and "child" not in state_output.lower():
            raise Exception(f"Child DUT state is not 'router' or 'child': {state_output}")
        ipaddr_output = run_ot_ctl("ipaddr", child_device)
        child_ip = run_ot_ctl("ipaddr mleid", child_device)
        if child_ip not in ipaddr_output:
            print(f"Warning: MLEID IP ({child_ip}) not explicitly found in general ipaddr output for child.")
        neighbor_table_output = run_ot_ctl("neighbor table", child_device)
        # Further parsing could be done to verify specific neighbors if needed

        print(f"\nTest Case 1.1.2 PASSED on devices {leader_device_id} (Leader) and {child_device_id} (Child)")
        return True
    except Exception as e:
        print(f"\nTest Case 1.1.2 FAILED on devices {leader_device_id} (Leader) and {child_device_id} (Child): {e}")
        return False

def test_stop_thread_network(device_id):
    """Automates test case 1.1.3: Stop a Thread network."""
    print(f"\n--- Running Test Case 1.1.3: Stop a Thread network on {device_id} ---")
    dut_device = {"type": DEVICE_TYPE_ADB, "name": device_id}

    try:
        print("\nProcedure: 1. Stop the Thread network.")
        run_ot_ctl("thread stop", dut_device)
        print("Thread stop command executed.")

        print("\nVerification: Check if the device state is 'disabled'.")
        state_output = run_ot_ctl("state", dut_device)
        print(f"Current Thread state: {state_output}")
        if "disabled" not in state_output.lower():
            raise Exception(f"DUT state is not 'disabled' after stopping Thread: {state_output}")
        
        print(f"\nTest Case 1.1.3 PASSED on device {device_id}")
        return True
    except Exception as e:
        print(f"\nTest Case 1.1.3 FAILED on device {device_id}: {e}")
        return False

def test_thread_routing_ping_as_router(leader_device_id, child_device_id):
    """Automates test case 1.1.4: Thread Routing (Ping as a router)."""
    print(f"\n--- Running Test Case 1.1.4: Thread Routing (Ping as a router) ---")
    leader_device = {"type": DEVICE_TYPE_ADB, "name": leader_device_id}
    child_device = {"type": DEVICE_TYPE_ADB, "name": child_device_id}

    try:
        leader_device_obj, child_device_obj = setup_thread_network_for_test(leader_device_id, child_device_id)
        
        print("Ensuring child device is router-eligible.")
        run_ot_ctl("routereligible enable", child_device_obj)
        time.sleep(2) # Give it a moment to process

        print("1. Check DUT is a router (or child, per user instruction).")
        max_attempts = 3 # Reduced to 3 attempts as per user instruction
        final_child_state = "child"
        for attempt in range(1, max_attempts + 1):
            state_output = run_ot_ctl("state", child_device_obj)
            print(f"Attempt {attempt}: Child (DUT) current Thread state: {state_output}")
            if "router" in state_output.lower():
                print("Child (DUT) is now a router.")
                final_child_state = "router"
                break
            elif "child" in state_output.lower():
                print("Child (DUT) is still a child.")
                final_child_state = "child"
            if attempt == max_attempts:
                print("Child did not become router naturally after max attempts. Proceeding with current state.")
            time.sleep(10) # Wait for child to promote to router or remain child

        print(f"DUT (Child) final observed state: {final_child_state}. Proceeding with ping tests.")


        print("2. Ping the reference device (Leader) from the DUT (Child).")
        ping_summary_child_to_leader = run_ping6_test(child_device_obj, leader_device_obj, size=128)
        if ping_summary_child_to_leader.get('loss') and float(ping_summary_child_to_leader['loss']) > 0:
            raise Exception(f"Ping (Child to Leader) failed: {ping_summary_child_to_leader['loss']}% packet loss.")
        print("Ping (Child to Leader) successful.")

        print("3. Ping the DUT (Child) from the reference device (Leader).")
        ping_summary_leader_to_child = run_ping6_test(leader_device_obj, child_device_obj)
        if ping_summary_leader_to_child.get('loss') and float(ping_summary_leader_to_child['loss']) > 0:
            raise Exception(f"Ping (Leader to Child) failed: {ping_summary_leader_to_child['loss']}% packet loss.")
        print("Ping (Leader to Child) successful.")

        print("\nVerification: All pings are successful.")
        print(f"\nTest Case 1.1.4 PASSED on devices {leader_device_id} (Leader) and {child_device_id} (Child/Router) with DUT state as {final_child_state}")
        return True
    except Exception as e:
        print(f"\nTest Case 1.1.4 FAILED on devices {leader_device_id} (Leader) and {child_device_id} (Child/Router): {e}")
        return False
    finally:
        teardown_thread_network_after_test(leader_device_id)

def test_thread_routing_ping_as_med_child(leader_device_id, child_device_id):
    """Automates test case 1.1.5: Thread Routing (Ping as a MED child)."""
    print(f"\n--- Running Test Case 1.1.5: Thread Routing (Ping as a MED child) ---")
    leader_device = {"type": DEVICE_TYPE_ADB, "name": leader_device_id}
    child_device = {"type": DEVICE_TYPE_ADB, "name": child_device_id}

    try:
        leader_device_obj, child_device_obj = setup_thread_network_for_test(leader_device_id, child_device_id)
        
        print("1. Set DUT as a MED child (routereligible disable).")
        run_ot_ctl("routereligible disable", child_device_obj)
        time.sleep(2) # Give it a moment to process

        print("Verifying DUT (Child) transitions to 'child' state.")
        max_attempts = 3 # Reduced to 3 attempts as per user instruction
        for attempt in range(1, max_attempts + 1):
            state_output = run_ot_ctl("state", child_device_obj)
            print(f"Attempt {attempt}: Child (DUT) current Thread state: {state_output}")
            if "child" in state_output.lower():
                print("Child (DUT) is now in 'child' state.")
                break
            elif attempt == max_attempts:
                raise Exception(f"Child (DUT) did not become a 'child' after {max_attempts} attempts. State: {state_output}")
            time.sleep(10) # Wait for state transition

        print("2. The DUT and the reference device should ping each other successfully.")
        
        print("Pinging Leader from Child (DUT)...")
        ping_summary_child_to_leader = run_ping6_test(child_device_obj, leader_device_obj)
        if ping_summary_child_to_leader.get('loss') and float(ping_summary_child_to_leader['loss']) > 0:
            raise Exception(f"Ping (Child to Leader) failed: {ping_summary_child_to_leader['loss']}% packet loss.")
        print("Ping (Child to Leader) successful.")

        print("Pinging Child (DUT) from Leader...")
        ping_summary_leader_to_child = run_ping6_test(leader_device_obj, child_device_obj)
        if ping_summary_leader_to_child.get('loss') and float(ping_summary_leader_to_child['loss']) > 0:
            raise Exception(f"Ping (Leader to Child) failed: {ping_summary_leader_to_child['loss']}% packet loss.")
        print("Ping (Leader to Child) successful.")

        print("\nVerification: All pings are successful.")
        print(f"\nTest Case 1.1.5 PASSED on devices {leader_device_id} (Leader) and {child_device_id} (MED Child)")
        return True
    except Exception as e:
        print(f"\nTest Case 1.1.5 FAILED on devices {leader_device_id} (Leader) and {child_device_id} (MED Child): {e}")
        return False
    finally:
        teardown_thread_network_after_test(leader_device_id)


def test_thread_routing_ping_as_sed_child(leader_device_id, child_device_id):
    """Automates test case 1.1.6: Thread Routing (Ping as a SED child)."""
    print(f"\n--- Running Test Case 1.1.6: Thread Routing (Ping as a SED child) ---")
    leader_device = {"type": DEVICE_TYPE_ADB, "name": leader_device_id}
    child_device = {"type": DEVICE_TYPE_ADB, "name": child_device_id}

    try:
        leader_device_obj, child_device_obj = setup_thread_network_for_test(leader_device_id, child_device_id)

        print("\nProcedure:")
        print("1. Stop DUT Thread.")
        run_ot_ctl("thread stop", child_device_obj)
        print("Thread stop command executed on Child DUT.")
        time.sleep(5)

        print("2. Set DUT as a SED child.")
        run_ot_ctl("mode n", child_device_obj) # "n" for sleepy end device (SED)
        run_ot_ctl("pollperiod 100", child_device_obj) # Set pollperiod for SED
        print("DUT set as SED child (mode n, pollperiod 100).")
        time.sleep(2)

        print("3. Start DUT Thread.")
        run_ot_ctl("thread start", child_device_obj)
        print("Thread start command executed on Child DUT.")
        
        print("Verifying DUT (Child) transitions to 'child' state.")
        max_attempts = 3 # Reduced to 3 attempts as per user instruction
        for attempt in range(1, max_attempts + 1):
            state_output = run_ot_ctl("state", child_device_obj)
            print(f"Attempt {attempt}: Child (DUT) current Thread state: {state_output}")
            if "child" in state_output.lower():
                print("Child (DUT) is now in 'child' state (SED).")
                break
            elif attempt == max_attempts:
                raise Exception(f"Child (DUT) did not become a 'child' after {max_attempts} attempts. State: {state_output}")
            time.sleep(10) # Wait for state transition

        print("4. The DUT and the reference device should ping each other successfully.")
        
        print("Pinging Leader from Child (DUT)...")
        ping_summary_child_to_leader = run_ping6_test(child_device_obj, leader_device_obj)
        if ping_summary_child_to_leader.get('loss') and float(ping_summary_child_to_leader['loss']) > 0:
            raise Exception(f"Ping (Child to Leader) failed: {ping_summary_child_to_leader['loss']}% packet loss.")
        print("Ping (Child to Leader) successful.")

        print("Pinging Child (DUT) from Leader...")
        ping_summary_leader_to_child = run_ping6_test(leader_device_obj, child_device_obj)
        if ping_summary_leader_to_child.get('loss') and float(ping_summary_leader_to_child['loss']) > 0:
            raise Exception(f"Ping (Leader to Child) failed: {ping_summary_leader_to_child['loss']}% packet loss.")
        print("Ping (Leader to Child) successful.")

        print("\nVerification: All pings are successful.")
        print(f"\nTest Case 1.1.6 PASSED on devices {leader_device_id} (Leader) and {child_device_id} (SED Child)")
        return True
    except Exception as e:
        print(f"\nTest Case 1.1.6 FAILED on devices {leader_device_id} (Leader) and {child_device_id} (SED Child): {e}")
        return False
    finally:
        teardown_thread_network_after_test(leader_device_id)

def test_thread_routing_ping_as_leader(leader_device_id, child_device_id):
    """Automates test case 1.1.7: Thread Routing (Ping as a leader)."""
    print(f"\n--- Running Test Case 1.1.7: Thread Routing (Ping as a leader) ---")
    # In this test, the Leader device is the DUT
    # The Child device is the Reference Device

    try:
        leader_device_obj, child_device_obj = setup_thread_network_for_test(leader_device_id, child_device_id)

        print("\nProcedure:")
        print("1. Reference device (Child) joined the DUT created Thread network (handled by setup).")
        
        print("2. Check that the reference device (Child) is a router (or child, per user instruction to relax).")
        max_attempts = 3
        final_child_state = "child" # Default if it doesn't become router
        for attempt in range(1, max_attempts + 1):
            state_output = run_ot_ctl("state", child_device_obj)
            print(f"Attempt {attempt}: Reference device (Child) current Thread state: {state_output}")
            if "router" in state_output.lower():
                print("Reference device (Child) is now a router.")
                final_child_state = "router"
                break
            elif "child" in state_output.lower():
                print("Reference device (Child) is still a child.")
                final_child_state = "child"
            if attempt == max_attempts:
                print("Reference device did not become router naturally after max attempts. Proceeding with current state (as child).")
            time.sleep(10)

        print("3. The DUT (Leader) and the reference device (Router/Child) should ping each other successfully.")
        
        print("Pinging Reference device (Router/Child) from DUT (Leader)...")
        ping_summary_leader_to_ref = run_ping6_test(leader_device_obj, child_device_obj)
        if ping_summary_leader_to_ref.get('loss') and float(ping_summary_leader_to_ref['loss']) > 0:
            raise Exception(f"Ping (Leader to Ref Device) failed: {ping_summary_leader_to_ref['loss']}% packet loss.")
        print("Ping (Leader to Ref Device) successful.")

        print("Pinging DUT (Leader) from Reference device (Router/Child)...")
        ping_summary_ref_to_leader = run_ping6_test(child_device_obj, leader_device_obj)
        if ping_summary_ref_to_leader.get('loss') and float(ping_summary_ref_to_leader['loss']) > 0:
            raise Exception(f"Ping (Ref Device to Leader) failed: {ping_summary_ref_to_leader['loss']}% packet loss.")
        print("Ping (Ref Device to Leader) successful.")
        
        print("4. Set the reference device (Router/Child) as a child.")
        run_ot_ctl("routereligible disable", child_device_obj) # Ensure it's not router-eligible
        run_ot_ctl("mode -", child_device_obj) # Sets it to MTD (Mobile Thread Device), usually means child
        run_ot_ctl("pollperiod 100", child_device_obj) # Set pollperiod
        print("Reference device set as child (mode -, pollperiod 100).")
        
        print("Verifying reference device (Child) transitions to 'child' state.")
        max_attempts = 3
        for attempt in range(1, max_attempts + 1):
            state_output = run_ot_ctl("state", child_device_obj)
            print(f"Attempt {attempt}: Reference device current Thread state: {state_output}")
            if "child" in state_output.lower():
                print("Reference device is now in 'child' state.")
                break
            elif attempt == max_attempts:
                raise Exception(f"Reference device did not become a 'child' after {max_attempts} attempts. State: {state_output}")
            time.sleep(10) # Wait for state transition

        print("5. The DUT (Leader) and the reference device (Child) should ping each other successfully.")
        
        print("Pinging Reference device (Child) from DUT (Leader) again...")
        ping_summary_leader_to_child_again = run_ping6_test(leader_device_obj, child_device_obj)
        if ping_summary_leader_to_child_again.get('loss') and float(ping_summary_leader_to_child_again['loss']) > 0:
            raise Exception(f"Ping (Leader to Child again) failed: {ping_summary_leader_to_child_again['loss']}% packet loss.")
        print("Ping (Leader to Child again) successful.")

        print("Pinging DUT (Leader) from Reference device (Child) again...")
        ping_summary_child_to_leader_again = run_ping6_test(child_device_obj, leader_device_obj)
        if ping_summary_child_to_leader_again.get('loss') and float(ping_summary_child_to_leader_again['loss']) > 0:
            raise Exception(f"Ping (Child to Leader again) failed: {ping_summary_child_to_leader_again['loss']}% packet loss.")
        print("Ping (Child to Leader again) successful.")

        print("\nVerification: All pings are successful.")
        print(f"\nTest Case 1.1.7 PASSED on devices {leader_device_id} (Leader) and {child_device_id} (Reference Device)")
        return True
    except Exception as e:
        print(f"\nTest Case 1.1.7 FAILED on devices {leader_device_id} (Leader) and {child_device_id} (Reference Device): {e}")
        return False
    finally:
        teardown_thread_network_after_test(leader_device_id)

def test_thread_network_leader_reset(leader_device_id, child_device_id):
    """Automates test case 1.1.9: Thread network leader reset."""
    print(f"\n--- Running Test Case 1.1.9: Thread network leader reset ---")
    print(f"Leader Device (DUT): {leader_device_id}, Child Device (Reference): {child_device_id}")

    leader_device_obj = {"type": DEVICE_TYPE_ADB, "name": leader_device_id}
    child_device_obj = {"type": DEVICE_TYPE_ADB, "name": child_device_id}

    try:
        # Procedure 1: Set the reference device to join the DUT created Thread network.
        # This is handled by setup_thread_network_for_test
        leader_device_obj, child_device_obj = setup_thread_network_for_test(leader_device_id, child_device_id)

        print("\nProcedure:")
        print("2. Stop the thread network of the DUT (Leader).")
        run_ot_ctl("thread stop", leader_device_obj)
        run_ot_ctl("ifconfig down", leader_device_obj)
        time.sleep(30) # Wait 30 seconds after ifconfig down
        print("Leader's Thread network stopped.")

        print("Verifying Leader's state is 'disabled'.")
        max_attempts = 3
        leader_state_disabled = False
        for attempt in range(1, max_attempts + 1):
            state_output = run_ot_ctl("state", leader_device_obj)
            print(f"Attempt {attempt}: Leader current Thread state: {state_output}")
            if "disabled" in state_output.lower():
                leader_state_disabled = True
                print("Leader is now in 'disabled' state.")
                break
            time.sleep(5)
        if not leader_state_disabled:
            raise Exception(f"Leader did not become 'disabled' after {max_attempts} attempts. State: {state_output}")

        print("3. The reference device should ping the DUT unsuccessfully.")
        print("Pinging DUT (Leader) from Reference device (Child) - expecting failure...")
        ping_summary_child_to_leader_unsuccessful = run_ping6_test(child_device_obj, leader_device_obj)
        # Verify that the ping truly failed (e.g., 100% packet loss)
        if not (ping_summary_child_to_leader_unsuccessful.get('loss') == '100.0' or ping_summary_child_to_leader_unsuccessful.get('received') == '0'):
            raise Exception(f"Ping from Child to Leader was successful, but expected to fail. Summary: {ping_summary_child_to_leader_unsuccessful}")
        print("Ping from Child to Leader was unsuccessful (as expected).")

        print("4. Restart the thread network of the DUT (Leader).")
        run_ot_ctl("ifconfig up", leader_device_obj)
        run_ot_ctl("thread start", leader_device_obj)
        time.sleep(30) # Wait 30 seconds after thread start
        print("Leader's Thread network restarted.")

        print("Verifying Leader's state is 'leader'.")
        leader_state_leader = False
        for attempt in range(1, max_attempts + 1):
            state_output = run_ot_ctl("state", leader_device_obj)
            print(f"Attempt {attempt}: Leader current Thread state: {state_output}")
            if "leader" in state_output.lower():
                leader_state_leader = True
                print("Leader is now in 'leader' state.")
                break
            time.sleep(10)
        if not leader_state_leader:
            raise Exception(f"Leader did not become 'leader' after {max_attempts} attempts. State: {state_output}")

        print("5. The DUT and the reference device should ping each other successfully.")
        
        print("Pinging Reference device (Child) from DUT (Leader) - expecting success...")
        ping_summary_leader_to_child_successful = run_ping6_test(leader_device_obj, child_device_obj)
        if ping_summary_leader_to_child_successful.get('loss') and float(ping_summary_leader_to_child_successful['loss']) > 0:
            raise Exception(f"Ping (Leader to Child) failed: {ping_summary_leader_to_child_successful['loss']}% packet loss.")
        print("Ping (Leader to Child) successful (as expected).")

        print("Pinging DUT (Leader) from Reference device (Child) - expecting success...")
        ping_summary_child_to_leader_successful = run_ping6_test(child_device_obj, leader_device_obj)
        if ping_summary_child_to_leader_successful.get('loss') and float(ping_summary_child_to_leader_successful['loss']) > 0:
            raise Exception(f"Ping (Child to Leader) failed: {ping_summary_child_to_leader_successful['loss']}% packet loss.")
        print("Ping (Child to Leader) successful (as expected).")

        print("\nVerification: All pings are working as expected.")
        print(f"\nTest Case 1.1.9 PASSED on devices {leader_device_id} (Leader) and {child_device_id} (Child)")
        return True
    except Exception as e:
        print(f"\nTest Case 1.1.9 FAILED on devices {leader_device_id} (Leader) and {child_device_id} (Child): {e}")
        return False
    finally:
        teardown_thread_network_after_test(leader_device_id)

def test_new_thread_network_partition(leader_device_id, child_device_id):
    """Automates test case 1.1.10: New partition of Thread network."""
    print(f"\n--- Running Test Case 1.1.10: New partition of Thread network ---")
    print(f"Leader Device (DUT): {leader_device_id}, Child Device (Reference): {child_device_id}")

    leader_device_obj = {"type": DEVICE_TYPE_ADB, "name": leader_device_id}
    child_device_obj = {"type": DEVICE_TYPE_ADB, "name": child_device_id}

    try:
        leader_device_obj, child_device_obj = setup_thread_network_for_test(leader_device_id, child_device_id)

        print("\nProcedure:")
        print("1. Stop the thread network of the reference device (Child).")
        run_ot_ctl("thread stop", child_device_obj)
        print("Child's Thread network stopped.")

        print("2. Check the state of the DUT (Leader) after ~120 seconds.")
        print("Waiting for 120 seconds for network to stabilize...")
        time.sleep(120) # Wait for partition to occur and leader to detect child's absence

        print("Verifying Leader's state is 'leader'.")
        max_attempts = 3
        leader_state_leader = False
        for attempt in range(1, max_attempts + 1):
            state_output = run_ot_ctl("state", leader_device_obj)
            print(f"Attempt {attempt}: Leader current Thread state: {state_output}")
            if "leader" in state_output.lower():
                leader_state_leader = True
                print("Leader is still in 'leader' state.")
                break
            time.sleep(10)
        if not leader_state_leader:
            raise Exception(f"Leader did not remain 'leader' after {max_attempts} attempts. State: {state_output}")

        print("3. Restart the thread network of the reference device (Child).")
        run_ot_ctl("thread start", child_device_obj)
        print("Child's Thread network restarted.")

        print("Waiting for child to re-join the network and stabilize (30 seconds)...")
        time.sleep(30) # Give time for child to re-join and network to converge

        print("4. The DUT and the reference device should ping each other successfully.")
        
        print("Pinging Reference device (Child) from DUT (Leader) - expecting success...")
        ping_summary_leader_to_child_successful = run_ping6_test(leader_device_obj, child_device_obj)
        if ping_summary_leader_to_child_successful.get('loss') and float(ping_summary_leader_to_child_successful['loss']) > 0:
            raise Exception(f"Ping (Leader to Child) failed: {ping_summary_leader_to_child_successful['loss']}% packet loss.")
        print("Ping (Leader to Child) successful (as expected).")

        print("Pinging DUT (Leader) from Reference device (Child) - expecting success...")
        ping_summary_child_to_leader_successful = run_ping6_test(child_device_obj, leader_device_obj)
        if ping_summary_child_to_leader_successful.get('loss') and float(ping_summary_child_to_leader_successful['loss']) > 0:
            raise Exception(f"Ping (Child to Leader) failed: {ping_summary_child_to_leader_successful['loss']}% packet loss.")
        print("Ping (Child to Leader) successful (as expected).")

        print("\nVerification: All pings are successful.")
        print(f"\nTest Case 1.1.10 PASSED on devices {leader_device_id} (Leader) and {child_device_id} (Child)")
        return True
    except Exception as e:
        print(f"\nTest Case 1.1.10 FAILED on devices {leader_device_id} (Leader) and {child_device_id} (Child): {e}")
        return False
    finally:
        teardown_thread_network_after_test(leader_device_id)

def test_message_forwarding(leader_device_id, child_device_id, dut2_device_name):
    """Automates test case 1.1.11: Message Forwarding."""
    print(f"\n--- Running Test Case 1.1.11: Message Forwarding ---")
    print(f"DUT1 (Leader): {leader_device_id}, Reference Device (Child): {child_device_id}, DUT2 (Child): {dut2_device_name}")

    leader_device_obj = {"type": DEVICE_TYPE_ADB, "name": leader_device_id}
    child_device_obj = {"type": DEVICE_TYPE_ADB, "name": child_device_id}
    # dut2_device_obj is now correctly created from dut2_device_name
    dut2_device_obj = {"type": DEVICE_TYPE_BOARD, "name": dut2_device_name} 

    try:
        # Setup DUT1 (Leader) and Reference Device (Child)
        leader_device_obj, child_device_obj = setup_thread_network_for_test(leader_device_id, child_device_id)

        print("\nProcedure:")
        print("1. Set DUT2 to join the DUT1 created Thread network.")
        # Pass the full dut2_device_obj to internal join function
        if not test_join_thread_network_internal(leader_device_id, dut2_device_obj):
            raise Exception("Failed to join DUT2 (Docker container) to the network.")
        print(f"DUT2 ({dut2_device_obj['name']}) successfully joined the network.")
        
        print("2. Set the reference device (Child) as a child.")
        run_ot_ctl("routereligible disable", child_device_obj)
        print("Reference device set as child (routereligible disable).")

        print("Verifying Reference device (Child) transitions to 'child' state.")
        max_attempts = 3
        for attempt in range(1, max_attempts + 1):
            state_output = run_ot_ctl("state", child_device_obj)
            print(f"Attempt {attempt}: Reference device current Thread state: {state_output}")
            if "child" in state_output.lower():
                print("Reference device is now in 'child' state.")
                break
            elif attempt == max_attempts:
                raise Exception(f"Reference device did not become a 'child' after {max_attempts} attempts. State: {state_output}")
            time.sleep(10) # Wait for state transition

        print("3. The DUT1 (Leader) and the reference device should ping each other successfully.")
        
        print("Pinging Reference device from DUT1 (Leader)...")
        ping_summary_leader_to_ref = run_ping6_test(leader_device_obj, child_device_obj)
        if ping_summary_leader_to_ref.get('loss') and float(ping_summary_leader_to_ref['loss']) > 0:
            raise Exception(f"Ping (Leader to Ref Device) failed: {ping_summary_leader_to_ref['loss']}% packet loss.")
        print("Ping (Leader to Ref Device) successful.")

        print("Pinging DUT1 (Leader) from Reference device...")
        ping_summary_ref_to_leader = run_ping6_test(child_device_obj, leader_device_obj)
        if ping_summary_ref_to_leader.get('loss') and float(ping_summary_ref_to_leader['loss']) > 0:
            raise Exception(f"Ping (Ref Device to Leader) failed: {ping_summary_ref_to_leader['loss']}% packet loss.")
        print("Ping (Ref Device to Leader) successful.")

        print("4. The DUT2 and the reference device should ping each other successfully.")
        
        print("Pinging Reference device from DUT2...")
        ping_summary_dut2_to_ref = run_ping6_test(dut2_device_obj, child_device_obj)
        if ping_summary_dut2_to_ref.get('loss') and float(ping_summary_dut2_to_ref['loss']) > 0:
            raise Exception(f"Ping (DUT2 to Ref Device) failed: {ping_summary_dut2_to_ref['loss']}% packet loss.")
        print("Ping (DUT2 to Ref Device) successful.")

        print("Pinging DUT2 from Reference device...")
        ping_summary_ref_to_dut2 = run_ping6_test(child_device_obj, dut2_device_obj)
        if ping_summary_ref_to_dut2.get('loss') and float(ping_summary_ref_to_dut2['loss']) > 0:
            raise Exception(f"Ping (Ref Device to DUT2) failed: {ping_summary_ref_to_dut2['loss']}% packet loss.")
        print("Ping (Ref Device to DUT2) successful.")

        print("\nVerification: All pings are successful.")
        print(f"\nTest Case 1.1.11 PASSED on devices {leader_device_id} (DUT1), {child_device_id} (Ref Device), {dut2_device_name} (DUT2)")
        return True
    except Exception as e:
        print(f"\nTest Case 1.1.11 FAILED on devices {leader_device_id} (DUT1), {child_device_id} (Ref Device), {dut2_device_name} (DUT2): {e}")
        return False
    finally:
        teardown_thread_network_after_test(leader_device_id, dut2_device_obj=dut2_device_obj)


def main():
    print("--- Thread Test Runner ---")
    adb_devices = get_adb_devices()
    docker_containers = get_docker_containers()

    all_devices = []
    for device_id in adb_devices:
        all_devices.append({"type": DEVICE_TYPE_ADB, "name": device_id})
    for container_name in docker_containers:
        all_devices.append({"type": DEVICE_TYPE_BOARD, "name": container_name})

    if len(all_devices) < 3:
        print("This test suite requires at least two ADB devices and one Docker container.")
        print(f"Found {len(adb_devices)} ADB devices and {len(docker_containers)} Docker containers.")
        print("Available ADB devices:")
        for i, dev_id in enumerate(adb_devices):
            print(f"{i+1}. {dev_id}")
        print("Available Docker containers:")
        for i, container_name in enumerate(docker_containers):
            print(f"{i+1}. {container_name}")
        return

    print("\nAvailable Devices:")
    for i, dev in enumerate(all_devices):
        print(f"{i+1}. {dev['name']} ({dev['type']})")

    # Select Leader device (DUT1)
    leader_device_id = None
    while True:
        try:
            choice = int(input("Select a device for the LEADER (DUT1 - ADB device, number): "))
            if 1 <= choice <= len(all_devices) and all_devices[choice - 1]['type'] == DEVICE_TYPE_ADB:
                leader_device_id = all_devices[choice - 1]['name']
                break
            else:
                print("Invalid choice. Please select an ADB device.")
        except ValueError:
            print("Invalid input. Please enter a number.")
    print(f"Leader device selected: {leader_device_id}")

    # Select Child device (Reference Device - ADB device)
    child_device_id = None
    remaining_adb_devices = [dev for dev in all_devices if dev['name'] != leader_device_id and dev['type'] == DEVICE_TYPE_ADB]
    if not remaining_adb_devices:
        print("No other ADB devices available for the Reference Device.")
        return
    if len(remaining_adb_devices) == 1:
        child_device_id = remaining_adb_devices[0]['name']
        print(f"Automatically selected Reference Device: {child_device_id}")
    else:
        print("\nAvailable ADB devices for Reference Device:")
        for i, dev in enumerate(remaining_adb_devices):
            print(f"{i+1}. {dev['name']}")
        while True:
            try:
                choice = int(input("Select a device for the Reference Device (ADB device, number): "))
                if 1 <= choice <= len(remaining_adb_devices):
                    child_device_id = remaining_adb_devices[choice - 1]['name']
                    break
                else:
                    print("Invalid choice. Please select an ADB device.")
            except ValueError:
                print("Invalid input. Please enter a number.")
    print(f"Reference Device selected: {child_device_id}")

    # Select DUT2 (Child - Docker Container)
    dut2_device_name = None
    remaining_docker_containers = [dev for dev in all_devices if dev['name'] != leader_device_id and dev['name'] != child_device_id and dev['type'] == DEVICE_TYPE_BOARD]
    if not remaining_docker_containers:
        print("No Docker containers available for DUT2.")
        return
    if len(remaining_docker_containers) == 1:
        dut2_device_name = remaining_docker_containers[0]['name']
        print(f"Automatically selected DUT2: {dut2_device_name}")
    else:
        print("\nAvailable Docker containers for DUT2:")
        for i, dev in enumerate(remaining_docker_containers):
            print(f"{i+1}. {dev['name']}")
        while True:
            try:
                choice = int(input("Select a device for DUT2 (Docker container, number): "))
                if 1 <= choice <= len(remaining_docker_containers):
                    dut2_device_name = remaining_docker_containers[choice - 1]['name']
                    break
                else:
                    print("Invalid choice. Please select a Docker container.")
            except ValueError:
                print("Invalid input. Please enter a number.")
    print(f"DUT2 selected: {dut2_device_name}")


    # Individual test case execution based on user's instruction "每一條都是分開來做的"
    test_cases = {
        "1": (test_create_thread_network, leader_device_id),
        "2": (test_join_thread_network, leader_device_id, child_device_id),
        "3": (test_stop_thread_network, leader_device_id), # This needs to be run on a device that has a network started
        "4": (test_thread_routing_ping_as_router, leader_device_id, child_device_id),
        "5": (test_thread_routing_ping_as_med_child, leader_device_id, child_device_id),
        "6": (test_thread_routing_ping_as_sed_child, leader_device_id, child_device_id),
        "7": (test_thread_routing_ping_as_leader, leader_device_id, child_device_id),
        "9": (test_thread_network_leader_reset, leader_device_id, child_device_id),
        "10": (test_new_thread_network_partition, leader_device_id, child_device_id),
        "11": (test_message_forwarding, leader_device_id, child_device_id, dut2_device_name),
    }

    print("\nSelect a test case to run:")
    print("1.1.1 Create a Thread network (Leader)")
    print("1.1.2 Join a Thread network (Child)")
    print("1.1.3 Stop a Thread network (Leader)")
    print("1.1.4 Thread Routing (Ping as a router)")
    print("1.1.5 Thread Routing (Ping as a MED child)")
    print("1.1.6 Thread Routing (Ping as a SED child)")
    print("1.1.7 Thread Routing (Ping as a leader)")
    print("1.1.9 Thread network leader reset")
    print("1.1.10 New partition of Thread network")
    print("1.1.11 Message Forwarding")
    print("A. Run ALL test cases sequentially")
    print("E. Exit")

    while True:
        choice = input("Enter your choice (1-11, A, E): ").upper()
        if choice == "E":
            print("Exiting test runner.")
            break
        elif choice == "A":
            # Run all test cases in a defined order
            # Note: 1.1.1, 1.1.2, 1.1.3 are more foundational or cleanup,
            # so they might not fit the individual setup/teardown perfectly if run in 'ALL'
            # For 'A' option, I'll run the routing tests which include setup/teardown
            print("Running all routing and network management tests (1.1.4, 1.1.5, 1.1.6, 1.1.7, 1.1.9, 1.1.10, 1.1.11) sequentially.")
            results = {}
            test_order = ["4", "5", "6", "7", "9", "10", "11"] # Order of tests

            for tc_key in test_order:
                test_func, leader_id, child_id = test_cases[tc_key][:3] # Extract leader and child IDs
                dut2_name = test_cases[tc_key][3] if len(test_cases[tc_key]) > 3 else None

                print(f"\n--- Running ALL test cases: {test_func.__name__} ---")
                try:
                    if dut2_name: # For 1.1.11
                        passed = test_func(leader_id, child_id, dut2_name)
                    else:
                        passed = test_func(leader_id, child_id)
                    results[tc_key] = "PASSED" if passed else "FAILED"
                except Exception as e:
                    results[tc_key] = f"FAILED with error: {e}"
                print(f"Result for Test Case {tc_key}: {results[tc_key]}")
            
            print("\n--- Summary of ALL Tests ---")
            for tc_key, result in results.items():
                print(f"Test Case {tc_key}: {result}")

            break # Exit after running all tests
        elif choice in test_cases:
            test_func, *args = test_cases[choice]
            print(f"\n--- Running selected test case: {test_func.__name__} ---")
            try:
                # Special handling for 1.1.1, 1.1.2, 1.1.3 which don't use setup_thread_network_for_test directly
                if choice == "1": # 1.1.1 Create
                    if test_func(args[0]):
                        print(f"Test Case {choice} PASSED.")
                    else:
                        print(f"Test Case {choice} FAILED.")
                elif choice == "2": # 1.1.2 Join
                    # To run 1.1.2 independently, we need 1.1.1 to be successful first
                    print("Running 1.1.1 (Create Leader) as pre-requisite for 1.1.2.")
                    if test_create_thread_network_internal(args[0]):
                        # Pass actual device object for child
                        child_dev_obj = {"type": DEVICE_TYPE_ADB, "name": args[1]}
                        if test_func(args[0], child_dev_obj):
                            print(f"Test Case {choice} PASSED.")
                        else:
                            print(f"Test Case {choice} FAILED.")
                        test_stop_thread_network(args[0]) # Cleanup after independent 1.1.2
                    else:
                        print(f"Pre-requisite 1.1.1 FAILED. Cannot run Test Case {choice}.")
                elif choice == "3": # 1.1.3 Stop
                    # To run 1.1.3 independently, we need a network up. Let's create one.
                    print("Running 1.1.1 (Create Leader) and 1.1.2 (Join Child) as pre-requisites for 1.1.3.")
                    # need to provide a valid child device ID for setup_thread_network_for_test
                    # For simplicity, assume child_device_id from main selection can be used
                    if setup_thread_network_for_test(args[0], child_device_id): # Use the child_device_id from main
                        if test_func(args[0]):
                            print(f"Test Case {choice} PASSED.")
                        else:
                            print(f"Test Case {choice} FAILED.")
                        teardown_thread_network_after_test(args[0]) # Cleanup
                    else:
                        print(f"Pre-requisites for 1.1.3 FAILED. Cannot run Test Case {choice}.")
                elif choice == "11": # Test 1.1.11 has 3 device IDs
                    if test_func(*args):
                        print(f"Test Case {choice} PASSED.")
                    else:
                        print(f"Test Case {choice} FAILED.")
                else: # Routing and network management tests (4, 5, 6, 7, 9, 10) already handle their own setup/teardown
                    if test_func(*args):
                        print(f"Test Case {choice} PASSED.")
                    else:
                        print(f"Test Case {choice} FAILED.")
            except Exception as e:
                print(f"Selected test case failed: {e}")
            break # Exit after running selected test
        else:
            print("Invalid choice. Please try again.")

if __name__ == "__main__":
    # Clean up dataset file from previous runs if it exists
    if os.path.exists(DATASET_FILE):
        os.remove(DATASET_FILE)
    main()