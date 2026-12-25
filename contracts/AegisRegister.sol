// SPDX-License-Identifier: Apache-2.0
// Copyright 2026 Robin Lefebvre. See NOTICE and TERMS.md.
pragma solidity 0.8.34;

/**
 * @title AegisRegister
 * @notice Minimal register of ledger-based securities (Art. 973d ff. CO) in which a holding moves only
 * with the signature of the AEGIS device whose address holds it. The signature covers the exact
 * receiver, amount, nonce, deadline and the hash of the rules the device applied (EIP-712), so whoever
 * submits the transaction can change none of them. The issuer keeps the list of eligible holders
 * (transfer restriction, Art. 685a CO) and issues shares, but cannot move a holding: the power of
 * disposal lies with the holder, not with the issuer (Art. 973d para. 2 no. 1 CO).
 * Not audited. Do not use with real assets.
 */
contract AegisRegister {
    bytes32 private constant DOMAIN_TYPEHASH =
        keccak256("EIP712Domain(string name,string version,uint256 chainId,address verifyingContract)");
    bytes32 public constant APPROVAL_TYPEHASH = keccak256(
        "TransferApproval(address from,address to,uint256 amount,uint256 nonce,uint256 deadline,bytes32 rules)"
    );
    // Half the order of secp256k1: above it, a second valid signature could be derived from the first.
    uint256 private constant MAX_S = 0x7FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF5D576E7357A4501DDFE92F46681B20A0;

    address public immutable ISSUER;
    uint256 public totalSupply;
    mapping(address holder => uint256) public balanceOf;
    mapping(address holder => bool) public eligible;
    mapping(address holder => uint256) public nonces;

    event EligibilitySet(address indexed holder, bool eligible);
    event Transfer(address indexed from, address indexed to, uint256 amount);
    event Approved(address indexed from, uint256 indexed nonce, bytes32 indexed rules, bytes32 digest);

    error OnlyIssuer();
    error InvalidInput();
    error NotEligible(address holder);
    error InsufficientBalance();
    error WrongNonce();
    error Expired();
    error InvalidApproval();

    constructor(address issuer) {
        if (issuer == address(0)) revert InvalidInput();
        ISSUER = issuer;
    }

    modifier onlyIssuer() {
        if (msg.sender != ISSUER) revert OnlyIssuer();
        _;
    }

    function setEligible(address holder, bool status) external onlyIssuer {
        if (holder == address(0)) revert InvalidInput();
        eligible[holder] = status;
        emit EligibilitySet(holder, status);
    }

    function issue(address to, uint256 amount) external onlyIssuer {
        if (amount == 0) revert InvalidInput();
        if (!eligible[to]) revert NotEligible(to);
        totalSupply += amount;
        balanceOf[to] += amount;
        emit Transfer(address(0), to, amount);
    }

    /// @notice Moves a holding. Anyone may submit it; only the holder's device can authorise it.
    function transferApproved(
        address from,
        address to,
        uint256 amount,
        uint256 nonce,
        uint256 deadline,
        bytes32 rules,
        uint8 v,
        bytes32 r,
        bytes32 s
    ) external {
        if (amount == 0) revert InvalidInput();
        if (block.timestamp > deadline) revert Expired();
        if (nonce != nonces[from]) revert WrongNonce();
        bytes32 digest = approvalDigest(from, to, amount, nonce, deadline, rules);
        if (uint256(s) > MAX_S) revert InvalidApproval();
        address signer = ecrecover(digest, v, r, s);
        if (signer == address(0) || signer != from) revert InvalidApproval();
        if (!eligible[from]) revert NotEligible(from);
        if (!eligible[to]) revert NotEligible(to);
        if (balanceOf[from] < amount) revert InsufficientBalance();

        nonces[from] = nonce + 1;
        balanceOf[from] -= amount;
        balanceOf[to] += amount;
        emit Approved(from, nonce, rules, digest);
        emit Transfer(from, to, amount);
    }

    function approvalDigest(address from, address to, uint256 amount, uint256 nonce, uint256 deadline, bytes32 rules)
        public
        view
        returns (bytes32)
    {
        bytes32 approval = keccak256(abi.encode(APPROVAL_TYPEHASH, from, to, amount, nonce, deadline, rules));
        return keccak256(abi.encodePacked("\x19\x01", domainSeparator(), approval));
    }

    function domainSeparator() public view returns (bytes32) {
        return keccak256(
            abi.encode(DOMAIN_TYPEHASH, keccak256("AEGIS Register"), keccak256("1"), block.chainid, address(this))
        );
    }
}
