// SPDX-License-Identifier: Apache-2.0
pragma solidity 0.8.34;

import {Test} from "forge-std/Test.sol";
import {AegisRegister} from "../../contracts/AegisRegister.sol";

contract AegisRegisterTest is Test {
    AegisRegister internal register;
    address internal issuer = makeAddr("issuer");
    address internal receiver = makeAddr("receiver");
    address internal attacker = makeAddr("attacker");
    address internal device;
    uint256 internal key;
    bytes32 internal constant RULES = keccak256("synthetic rules");

    function setUp() public {
        (device, key) = makeAddrAndKey("device");
        register = new AegisRegister(issuer);
        vm.startPrank(issuer);
        register.setEligible(device, true);
        register.setEligible(receiver, true);
        register.issue(device, 1000);
        vm.stopPrank();
    }

    function sign(uint256 k, address to, uint256 amount, uint256 nonce, uint256 deadline)
        internal
        view
        returns (uint8 v, bytes32 r, bytes32 s)
    {
        return vm.sign(k, register.approvalDigest(device, to, amount, nonce, deadline, RULES));
    }

    function test_AnyoneCanSubmitWhatTheDeviceApproved() public {
        uint256 deadline = block.timestamp + 600;
        (uint8 v, bytes32 r, bytes32 s) = sign(key, receiver, 250, 0, deadline);
        vm.prank(attacker);
        register.transferApproved(device, receiver, 250, 0, deadline, RULES, v, r, s);
        assertEq(register.balanceOf(device), 750);
        assertEq(register.balanceOf(receiver), 250);
        assertEq(register.nonces(device), 1);
        assertEq(register.totalSupply(), 1000);

        vm.expectRevert(AegisRegister.WrongNonce.selector);
        register.transferApproved(device, receiver, 250, 0, deadline, RULES, v, r, s);
    }

    function test_EveryChangedFieldIsRefused() public {
        uint256 deadline = block.timestamp + 600;
        (uint8 v, bytes32 r, bytes32 s) = sign(key, receiver, 250, 0, deadline);
        vm.prank(issuer);
        register.setEligible(attacker, true);

        vm.expectRevert(AegisRegister.InvalidApproval.selector);
        register.transferApproved(device, attacker, 250, 0, deadline, RULES, v, r, s);
        vm.expectRevert(AegisRegister.InvalidApproval.selector);
        register.transferApproved(device, receiver, 251, 0, deadline, RULES, v, r, s);
        vm.expectRevert(AegisRegister.InvalidApproval.selector);
        register.transferApproved(device, receiver, 250, 0, deadline + 1, RULES, v, r, s);
        vm.expectRevert(AegisRegister.InvalidApproval.selector);
        register.transferApproved(device, receiver, 250, 0, deadline, keccak256("other"), v, r, s);
        assertEq(register.balanceOf(device), 1000);
    }

    function test_AnotherKeyCannotApprove() public {
        uint256 deadline = block.timestamp + 600;
        (, uint256 otherKey) = makeAddrAndKey("other device");
        (uint8 v, bytes32 r, bytes32 s) = sign(otherKey, receiver, 250, 0, deadline);
        vm.expectRevert(AegisRegister.InvalidApproval.selector);
        register.transferApproved(device, receiver, 250, 0, deadline, RULES, v, r, s);
        vm.expectRevert(AegisRegister.InvalidApproval.selector);
        register.transferApproved(address(0), receiver, 1, 0, deadline, RULES, 27, bytes32(0), bytes32(0));
    }

    function test_SecondFormOfASignatureIsRefused() public {
        uint256 deadline = block.timestamp + 600;
        (uint8 v, bytes32 r, bytes32 s) = sign(key, receiver, 250, 0, deadline);
        uint256 order = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141;
        vm.expectRevert(AegisRegister.InvalidApproval.selector);
        register.transferApproved(
            device, receiver, 250, 0, deadline, RULES, v == 27 ? 28 : 27, r, bytes32(order - uint256(s))
        );
    }

    function test_ExpiryEligibilityAndBalance() public {
        uint256 deadline = block.timestamp + 600;
        (uint8 v, bytes32 r, bytes32 s) = sign(key, attacker, 250, 0, deadline);
        vm.expectRevert(abi.encodeWithSelector(AegisRegister.NotEligible.selector, attacker));
        register.transferApproved(device, attacker, 250, 0, deadline, RULES, v, r, s);

        (v, r, s) = sign(key, receiver, 1001, 0, deadline);
        vm.expectRevert(AegisRegister.InsufficientBalance.selector);
        register.transferApproved(device, receiver, 1001, 0, deadline, RULES, v, r, s);

        (v, r, s) = sign(key, receiver, 250, 0, deadline);
        vm.prank(issuer);
        register.setEligible(device, false);
        vm.expectRevert(abi.encodeWithSelector(AegisRegister.NotEligible.selector, device));
        register.transferApproved(device, receiver, 250, 0, deadline, RULES, v, r, s);

        vm.warp(deadline + 1);
        vm.expectRevert(AegisRegister.Expired.selector);
        register.transferApproved(device, receiver, 250, 0, deadline, RULES, v, r, s);
    }

    function test_OnlyTheIssuerAdmitsAndIssues() public {
        vm.expectRevert(AegisRegister.OnlyIssuer.selector);
        register.setEligible(attacker, true);
        vm.expectRevert(AegisRegister.OnlyIssuer.selector);
        register.issue(device, 1);
        vm.startPrank(issuer);
        vm.expectRevert(abi.encodeWithSelector(AegisRegister.NotEligible.selector, attacker));
        register.issue(attacker, 1);
        vm.expectRevert(AegisRegister.InvalidInput.selector);
        register.issue(device, 0);
        vm.expectRevert(AegisRegister.InvalidInput.selector);
        register.setEligible(address(0), true);
        vm.stopPrank();
        vm.expectRevert(AegisRegister.InvalidInput.selector);
        new AegisRegister(address(0));
    }

    /// The issuer has no function that moves a holding: its own signature is not the holder's.
    function test_IssuerCannotMoveAHolding() public {
        (address signer, uint256 issuerKey) = makeAddrAndKey("issuer");
        assertEq(signer, issuer);
        uint256 deadline = block.timestamp + 600;
        (uint8 v, bytes32 r, bytes32 s) = sign(issuerKey, receiver, 250, 0, deadline);
        vm.prank(issuer);
        vm.expectRevert(AegisRegister.InvalidApproval.selector);
        register.transferApproved(device, receiver, 250, 0, deadline, RULES, v, r, s);
    }

    /// Signature produced by the firmware's own code for the key 0x...01, on chain 31337 (test/firmware).
    function test_AcceptsASignatureFromTheFirmware() public {
        string memory file = "test/firmware/vector.json";
        string memory json = vm.readFile(file);
        AegisRegister at = AegisRegister(vm.parseJsonAddress(json, ".contract"));
        vm.chainId(vm.parseJsonUint(json, ".chainId"));
        vm.etch(address(at), address(register).code);
        assertEq(
            at.approvalDigest(
                vm.parseJsonAddress(json, ".from"),
                vm.parseJsonAddress(json, ".to"),
                vm.parseJsonUint(json, ".amount"),
                vm.parseJsonUint(json, ".nonce"),
                vm.parseJsonUint(json, ".deadline"),
                vm.parseJsonBytes32(json, ".rules")
            ),
            vm.parseJsonBytes32(json, ".digest")
        );
        address signer = ecrecover(
            vm.parseJsonBytes32(json, ".digest"),
            uint8(vm.parseJsonUint(json, ".v")),
            vm.parseJsonBytes32(json, ".r"),
            vm.parseJsonBytes32(json, ".s")
        );
        assertEq(signer, vm.parseJsonAddress(json, ".from"));
    }
}
