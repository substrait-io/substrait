# Scalar Functions

A function is a scalar function if that function takes in values from a single record and produces an output value. To clearly specify the definition of functions, Substrait declares an extensible specification plus binding approach to function resolution. A scalar function signature includes the following properties:

| Property               | Description                                                                                                                                                                                                                                                                                                                                                                                           | Required                            |
| ---------------------- |-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------| ----------------------------------- |
| Name                   | One or more user-friendly, case-sensitive UTF-8 strings that are used to reference this function. | At least one value is required.     |
| List of arguments      | Argument properties are defined below. Arguments can be fully defined or calculated with a type expression. See further details below.                                                                                                                                                                                                                                                                | Optional, defaults to niladic.      |
| Deterministic          | Whether this function is expected to reproduce the same output when it is invoked multiple times with the same input. This informs a plan consumer on whether it can constant-reduce the defined function. An example would be a random() function, which is typically expected to be evaluated repeatedly despite having the same set of inputs.                                                     | Optional, defaults to true.         |
| Session Dependent      | Whether this function is influenced by the session context it is invoked within. For example, a function may be influenced by a user who is invoking the function, the time zone of a session, or some other non-obvious parameter. This can inform caching systems on whether a particular function is cacheable.                                                                                    | Optional, defaults to false.        |
| Variadic Behavior      | Whether the last argument of the function is variadic or a single argument.  If variadic, the argument can optionally have a lower bound (minimum number of instances) and an upper bound (maximum number of instances).                                                                                                                                                                              | Optional, defaults to single value. |
| Nullability Handling | Describes how nullability of input arguments maps to nullability of output arguments. Three options are: `MIRROR`, `DECLARED_OUTPUT` and `DISCRETE`. More details about nullability handling are listed below.                                                                                                                                                                                        | Optional, defaults to `MIRROR` |
| Description            | Additional description of function for implementers or users. Should be written human-readable to allow exposure to end users. Can be specified at the function level and/or on individual implementations to document overload-specific behavior.                                                                                                                         | Optional                            |
| Return Value | The output type of the expression.  Return types can be expressed as a fully-defined type or a type expression. See below for more on type expressions.                                                                                                                                                                                                                                               | Required                            |
| Implementation Map     | A map of implementation locations for one or more implementations of the given function. Each key is a function implementation type. Implementation types include examples such as: AthenaArrowLambda, TrinoV361Jar, ArrowCppKernelEnum, GandivaEnum, LinkedIn Transport Jar, etc. [Definition TBD]. Implementation type has one or more properties associated with retrieval of that implementation. | Optional                            |



## Argument Types

There are three main types of arguments: value arguments, type arguments, and enumerations.  Every defined argument must be specified in every invocation of the function.  When specified, the position of these arguments in the function invocation must match the position of the arguments as defined in the YAML function definition.

* Value arguments: arguments that refer to a data value. These could be constants (literal expressions defined in the plan) or variables (a reference expression that references data being processed by the plan). This is the most common type of argument. The value of a value argument is not available in output derivation, but its type is. Value arguments can be declared in one of two ways: concrete or parameterized. Concrete types are either simple types or compound types with all parameters fully defined (without referencing any type arguments). Examples include `i32`, `fp32`, `VARCHAR<20>`, `List<fp32>`, etc. Parameterized types are discussed further below.
* Type arguments: arguments that are used only to inform the evaluation and/or type derivation of the function. For example, you might have a function which is `truncate(<type> DECIMAL<P0,S0>, <value> DECIMAL<P1, S1>, <value> i32)`. This function declares two value arguments and a type argument. The difference between them is that the type argument has no value at runtime, while the value arguments do.
* Enumeration: arguments that require the caller to specify exactly one value from a fixed set of declared string values. They represent choices that are integral to the function's core semantics. An example is `extract([DAY|YEAR|MONTH], <date value>)`, where the caller must specify which date part to extract. Note, the value of an enumeration argument cannot be used in type derivation.

#### Value Argument Properties

| Property    | Description                                                   | Required                                                   |
| ----------- | ------------------------------------------------------------- | ---------------------------------------------------------- |
| Name        | A human-readable name for this argument to help clarify use.  | Optional, defaults to a name based on position (e.g. `arg0`) |
| Description | Additional description of this argument.                      | Optional                                                   |
| Value       | A fully defined type or a type expression.                    | Required                                                   |
| Constant    | Whether this argument is required to be a constant for invocation. For example, in some system a regular expression pattern would only be accepted as a literal and not a column value reference. | Optional, defaults to false                                |

#### Type Argument Properties

| Property    | Description                                                         | Required                                                   |
| ----------- | ------------------------------------------------------------------- | ---------------------------------------------------------- |
| Type        | A partially or completely parameterized type. E.g. `List<K>` or `K` | Required                                                   |
| Name        | A human-readable name for this argument to help clarify use.        | Optional, defaults to a name based on position (e.g. `arg0`) |
| Description | Additional description of this argument.                            | Optional                                                   |

#### Enumeration Argument Properties

| Property    | Description                                                   | Required                                                     |
| ----------- | ------------------------------------------------------------- | ------------------------------------------------------------ |
| Options     | List of member names, or map from member name to ordinal      | Required                                                     |
| Name        | A human-readable name for this argument to help clarify use.  | Optional, defaults to a name based on position (e.g. `arg0`) |
| Description | Additional description of this argument.                      | Optional                                                     |

Explicit argument names must be unique within a function implementation.

#### Binding an enumeration argument

A call selects a member by name (`FunctionArgument.enum`, matched case-insensitively) or by unsigned 32-bit number (`FunctionArgument.enum_ordinal`). The number is local to the **argument of the selected function implementation**, not to the function name or extension as a whole. For a variadic argument, each repetition uses the same declaration.

* With a list, the ordinal is the zero-based index: `options: [YEAR, MONTH, DAY]` assigns `0` to `YEAR`.
* With a map, the values are the ordinals; gaps are allowed and key order has no meaning. Ordinals must be unique within the map, and its member names must be distinct under case-insensitive matching. In the example below, `0` selects `MONTH`.

```yaml
--8<-- "examples/extensions/enum_ordinals.yaml"
```

Producers may use an ordinal only when the producer and consumer can identify the **same immutable revision** of the extension definition, including on replay. One way to pin a revision is to publish it under a distinct, immutable extension URN. The plan's Substrait version is not an extension revision. If the revision is not pinned, send only the name. A separately identified revision may reorder a list or reuse a retired number: plans pinned to the earlier revision keep its meaning.

Consumers must use `enum_ordinal` when present, including when it is zero. They must reject the invocation if they cannot resolve the pinned revision, the ordinal has no member, or the ordinal is supplied with a type or value argument. They must not fall back to the name on a lookup failure. When the ordinal is absent, the existing name binding is unchanged.

For binary consumers that may not recognize the new field, producers emitting an ordinal must also write the equivalent name. Ordinal-only calls require a consumer that supports them. For older strict ProtoJSON or text-format readers, send only the name; an unknown field can be a parse error. Similarly, use the list form for YAML tooling that does not support maps.

## Options

In addition to arguments, each function call may specify zero or more options. Options allow a producer to express preferences about how a consumer handles corner cases or engine-specific behavior. Unlike enumeration arguments, options are not required. If a producer omits an option, the consumer is free to choose any supported behavior. Options are named (not positional) and are not part of the function signature. See [Enumeration Arguments vs Options](#enumeration-arguments-vs-options) for a detailed comparison.

An example is `OVERFLOW_BEHAVIOR:[OVERFLOW, SATURATE, ERROR]`. If unspecified, the engine is free to use any of the three choices or even some alternative behavior (e.g. setting the value to null on overflow). If specified, the engine would be expected to behave as specified or reject the plan. Note, the value of an option cannot be used in type derivation.

### Option Preference

A producer may specify multiple values for an option.  If the producer does so then the consumer must deliver the first behavior in the list of values that the consumer is capable of delivering.  For example, considering overflow as defined above, if a producer specified `[ERROR, SATURATE]` then the consumer must deliver `ERROR` if it is capable of doing so.  If it is not then it may deliver `SATURATE`.  If the consumer cannot deliver either behavior then it is an error and the consumer must reject the plan.

#### Option Properties

| Property | Description                              | Required |
| -------- | ---------------------------------------- | -------- |
| Values   | A list of valid strings for this option. | Required |
| Name     | A human-readable name for this option.   | Required |

### Enumeration Arguments vs Options

Both enumeration arguments and options accept values from a fixed set of strings, but they serve different purposes. As a general rule, prefer enumeration arguments for anything the caller must decide for the function to be meaningful. Options are best suited for engine-level behavioral properties (like overflow or rounding mode) where a reasonable default exists and the caller may not care which behavior the engine picks.

| | Enumeration Argument | Option |
| --- | --- | --- |
| Required? | Yes, must be specified by the producer | No, may be omitted |
| Semantics | Core to the function's operation (e.g., which date component to extract) | Behavioral preference for corner cases or engine-specific behavior (e.g., overflow handling) |
| Position | Positional, part of the argument list | Named, separate from arguments |
| In function signature? | Yes (as `req`) | No |
| If omitted | Invalid plan | Consumer chooses its own behavior |

!!! warning "YAML keyword overlap"

    In the YAML extension format, both enumeration arguments and function-level options use the keyword `options`. An enumeration argument declares its list or map inside `args`, while a function-level option appears under a top-level `options` key with named sub-keys and a `values` list. Take care not to confuse the two when reading or writing extension YAML files.

    ```yaml
    args:
      - name: component
        options: [YEAR, MONTH, DAY] # enumeration argument
      - name: x
        value: precision_timestamp<6>
    ```

    ```yaml
    options: # function-level options
      overflow:
        values: [SILENT, SATURATE, ERROR]
    ```



## Nullability Handling

| Mode            | Description                                                  |
| --------------- | ------------------------------------------------------------ |
| `MIRROR`          | This means that the function has the behavior that if at least one of the input arguments are nullable, the return type is also nullable. If all arguments are non-nullable, the return type will be non-nullable. An implementation that declares no arguments therefore has a non-nullable return type, since there are no nullable inputs to propagate. Since the nullability of the output is determined by the nullability of the inputs, argument types and return types must not include nullability markers (`?`). The function binds regardless of argument nullability. An example of a function with `MIRROR` nullability is the `add` function. |
| `DECLARED_OUTPUT` | This means that the function accepts input arguments of any nullability. The nullability of the output is determined solely by the return type expression. Since the nullability of the inputs is not considered, argument types must not include nullability markers (`?`). The function binds regardless of argument nullability. An example of a function with `DECLARED_OUTPUT` nullability is the `is_null()` function where the output is always `boolean` independent of the nullability of the input. |
| `DISCRETE`        | `DISCRETE` nullability extends `DECLARED_OUTPUT`. The output nullability must still match the return type expression's nullability. Additionally, the input and arguments all define concrete nullabilities and can only be bound to the types that have those nullabilities. For example, if a type input is declared as `i64?` and one has an `i64` literal, the `i64` literal must be cast to `i64?` to allow the operation to bind. |

### Nullability and `any` Type Binding

The nullability mode also determines how [`any` types](../extensions/index.md#any-types) bind to concrete argument types. All type components except the outermost nullability must match structurally.

- With `MIRROR` or `DECLARED_OUTPUT`, the outermost nullability of each argument is stripped before binding. It is only used to [determine the output nullability](#nullability-handling). These modes do not allow nullable parameters in the signature.
- With `DISCRETE`, the outermost nullability of each argument must match the nullability declared at the corresponding position in the signature. For example, `fn(any1, any1?)` requires a non-nullable first argument and a nullable second argument.

Detailed examples for both [concrete types](#concrete-types) and [`any` type binding](#any-type-binding) follow below.

### Nullability Binding Examples

#### Concrete Types

[`add`](https://github.com/substrait-io/substrait/blob/main/extensions/functions_arithmetic.yaml#:~:text=%2D-,name%3A%20%22add%22,-description%3A%20%22Add%20two) is declared as `add(i32, i32) -> i32` with `MIRROR` nullability. `add(i32?, i32)`, `add(i32, i32?)`, and `add(i32?, i32?)` all return `i32?` because at least one argument is nullable, but `add(i32, i32)` returns `i32` because all arguments are non-nullable.

[`is_null`](https://github.com/substrait-io/substrait/blob/main/extensions/functions_comparison.yaml#:~:text=%2D-,name%3A%20%22is_null%22,-description%3A%20Whether) is declared as `is_null(i64) -> boolean` with `DECLARED_OUTPUT` nullability. Both `is_null(i64)` and `is_null(i64?)` return `boolean` because the output type is determined solely by the declared return type regardless of input nullability.

#### `any` Type Binding

The following examples show how `any` type parameters bind across the different nullability modes. Note that only the outermost nullability is stripped for binding (and only under `MIRROR` or `DECLARED_OUTPUT`); nested nullability within compound types (e.g. `list<i32?>`) is preserved and must match structurally.

| Definition | Nullability Handling | Invocation | Matches? | `any1` binds to | Returns | Reason |
| --- | --- | --- | --- | --- | --- | --- |
| `f(any1, any1) -> any1` | `MIRROR` | `f(i32, i32)` | Yes | `i32` | `i32` | Both arguments non-nullable; MIRROR keeps output non-nullable |
| `f(any1, any1) -> any1` | `MIRROR` | `f(i32?, i32)` | Yes | `i32` | `i32?` | Outermost nullability stripped before binding; MIRROR propagates it to output |
| `f(any1, any1) -> any1` | `MIRROR` | `f(i32, i32?)` | Yes | `i32` | `i32?` | Outermost nullability stripped before binding; MIRROR propagates it to output |
| `f(any1, any1) -> any1` | `MIRROR` | `f(i32?, i32?)` | Yes | `i32` | `i32?` | Outermost nullability stripped from both before binding; MIRROR propagates it to output |
| `h(list<any1>, list<any1>) -> list<any1>` | `MIRROR` | `h(list<i32>, list<i32>)` | Yes | `i32` | `list<i32>` | Both args non-nullable; outer list stays non-nullable under MIRROR |
| `h(list<any1>, list<any1>) -> list<any1>` | `MIRROR` | `h(list?<i32>, list<i32>)` | Yes | `i32` | `list?<i32>` | Outermost nullability stripped before binding; MIRROR propagates it to output |
| `h(list<any1>, list<any1>) -> list<any1>` | `MIRROR` | `h(list<i32?>, list<i32?>)` | Yes | `i32?` | `list<i32?>` | Inner nullability is not stripped; both args agree so `any1` binds to `i32?` |
| `h(list<any1>, list<any1>) -> list<any1>` | `MIRROR` | `h(list<i32>, list<i32?>)` | No | | | Inner nullability is not stripped; `list<i32>` and `list<i32?>` are structurally different |
| `j(any1, list<any1?>) -> any1` | `MIRROR` | `j(i32, list<i32?>)` | Yes | `i32` | `i32` | Type variables can bind across structurally different arguments; second arg element type `i32?` matches `any1?` |
| `j(any1, list<any1?>) -> any1` | `MIRROR` | `j(i32, list<i32>)` | No | | | Second arg element type `i32` doesn't match `any1?` (requires nullable element) |
| `j(any1, list<any1?>) -> any1` | `MIRROR` | `j(i32, list<fp64?>)` | No | | | `any1` binds to `i32` from the first arg but second arg element type `fp64?` doesn't match `i32?` |
| `d(any1, any1) -> any1?` | `DECLARED_OUTPUT` | `d(i32, i32)` | Yes | `i32` | `i32?` | Both arguments non-nullable; output nullability comes from the signature (`any1?`) |
| `d(any1, any1) -> any1?` | `DECLARED_OUTPUT` | `d(i32?, i32)` | Yes | `i32` | `i32?` | Outermost nullability stripped before binding; output nullability still comes from the signature |
| `d(any1, any1) -> any1?` | `DECLARED_OUTPUT` | `d(i32?, i32?)` | Yes | `i32` | `i32?` | Outermost nullability stripped from both before binding; output nullability still comes from the signature |
| `g(any1, any1) -> any1` | `DISCRETE` | `g(i32, i32)` | Yes | `i32` | `i32` | Matches signature exactly; both arguments non-nullable |
| `g(any1, any1) -> any1` | `DISCRETE` | `g(i32?, i32?)` | No | | | Both arguments are nullable but signature requires non-nullable |
| `g(any1, any1) -> any1` | `DISCRETE` | `g(i32, i32?)` | No | | | Second argument is nullable but signature requires non-nullable |
| `g2(any1, any1?) -> any1?` | `DISCRETE` | `g2(i32, i32?)` | Yes | `i32` | `i32?` | Matches declared outer nullabilities (non-nullable, nullable); return type is `any1?` = `i32?` |
| `g2(any1, any1?) -> any1?` | `DISCRETE` | `g2(i32, i32)` | No | | | Second argument is non-nullable but signature requires nullable |
| `g2(any1, any1?) -> any1?` | `DISCRETE` | `g2(i32?, i32?)` | No | | | First argument is nullable but signature requires non-nullable |

## Parameterized Types

Types are parameterized by two types of values: by inner types (e.g. `List<K>`) and numeric values (e.g. `DECIMAL<P,S>`). Parameter names are simple strings (frequently a single character). There are two types of parameters: integer parameters and type parameters.

When the same parameter name is used multiple times in a function definition, the function can only bind if the exact same value is used for all parameters of that name. For example, if one had a function with a signature of `fn(VARCHAR<N>, VARCHAR<N>)`, the function would be only be usable if both `VARCHAR` types had the same length value `N`. This necessitates that all instances of the same parameter name must be of the same parameter type (all instances are a type parameter or all instances are an integer parameter).

#### Type Parameter Resolution in Variadic Functions

When the last argument of a function is variadic and declares a type parameter e.g. `fn(A, B, C...)`, the C parameter can be marked as either consistent or inconsistent. If marked as consistent, the function can only be bound to arguments where all the C types are the same concrete type. If marked as inconsistent, each unique C can be bound to a different type within the constraints of what T allows.

 

## Output Type Derivation

### Concrete Return Types

A concrete return type is one that is fully known at function definition time. Examples of simple concrete return types would be things such as `i32`, `fp32`. For compound types, a concrete return type must be fully declared. Example of fully defined compound types: `VARCHAR<20>`, `DECIMAL<25,5>`

### Return Type Expressions

Any function can declare a return type expression. A return type expression uses a simplified set of expressions to describe how the return type should be returned. For example, a return expression could be as simple as the return of parameter declared in the arguments. For example `f(List<K>) => K` or can be a simple mathematical or conditional expression such as `add(decimal<a,b>, decimal<c,d>) => decimal<a+c, b+d>`. For the simple expression language, there is a very narrow set of types:

* Integer: 64-bit signed integer (can be a literal or a parameter value)
* Boolean: True and False
* Type: A Substrait type (with possibly additional embedded expressions)

These types are evaluated using a small set of operations to support common scenarios. List of valid operations:

```
Math: +, -, *, /, min, max
Boolean: AND, OR, !
Comparison: <, >, <=, >=, =, !=
Conditional: if ... then ... else ..., ... ? ... : ...
Parameters: type, integer
Literals: type, integer
```

`AND` and `OR` are keywords, and all keywords in a type expression are case-insensitive. Note that the boolean operators are spelled `AND`, `OR` and `!`, and equality is spelled `=` and `!=` -- not `&&`, `||` or `==`.

#### Operator Precedence

Sub-expressions may be grouped with parentheses, and grouping always takes precedence over the table below. Without parentheses, operators bind in this order:

| Precedence | Operators | Associativity |
| ---------- | --------- | ------------- |
| 1 (tightest) | grouping `( )`, function call `f(...)` | n/a |
| 2 | `!` | right (unary prefix) |
| 3 | `*` `/` | left |
| 4 | `+` `-` | left |
| 5 | `<` `>` `<=` `>=` | left |
| 6 | `=` `!=` | left |
| 7 | `AND` | left |
| 8 | `OR` | left |
| 9 | `if ... then ... else ...` | right |
| 10 (loosest) | `... ? ... : ...` | right |

See [`grammar/SubstraitType.g4`](https://github.com/substrait-io/substrait/blob/main/grammar/SubstraitType.g4) for the formal grammar.

##### Examples

| Expression | Binds as |
| ---------- | -------- |
| `P - S + 1` | `(P - S) + 1` |
| `S1 + P2 * 2` | `S1 + (P2 * 2)` |
| `!a AND b` | `(!a) AND b` |
| `c1 ? 1 : c2 ? 2 : 3` | `c1 ? 1 : (c2 ? 2 : 3)` |
| `if a then b else if c then d else e` | `if a then b else (if c then d else e)` |
| `if a ? b : c then d else e` | `if (a ? b : c) then d else e` |
| `if a then b ? c : d else e` | `if a then (b ? c : d) else e` |
| `a ? b ? c : d : e` | `a ? (b ? c : d) : e` |
| `if a then b else c ? d : e` | `(if a then b else c) ? d : e` |
| `if a then b else c AND d` | `if a then b else (c AND d)` |
| `x AND if a then b else c` | `x AND (if a then b else c)` |

Fully defined with argument types:

* `type_parameter(string name) => type`
* `integer_parameter(string name) => integer`
* `not(boolean x) => boolean` 
* `and(boolean a, boolean b) => boolean` 
* `or(boolean a, boolean b) => boolean` 
* `multiply(integer a, integer b) => integer`
* `divide(integer a, integer b) => integer`
* `add(integer a, integer b) => integer`
* `subtract(integer a, integer b) => integer`
* `min(integer a, integer b) => integer`
* `max(integer a, integer b) => integer`
* `equal(integer a, integer b) => boolean`
* `greater_than(integer a, integer b) => boolean`
* `less_than(integer a, integer b) => boolean`
* `covers(Type a, Type b) => boolean` Covers means that type b matches type A for as much as type B is defined. For example, if type A is `VARCHAR<20>` and type B is `VARCHAR<N>`, type B would be considered covering. Similarlily if type A was `List<Struct<a:f32, b:f32>>`and type B was `List<Struct<>>`, it would be considered covering. Note that this is directional "as in B covers A" or "B can be further enhanced to match the definition A".
* `if(boolean a) then (integer) else (integer)`
* `if(boolean a) then (type) else (type)`

#### Example Type Expressions

For reference, here are are some common output type derivations and how they can be expressed with a return type expression:

| Operation                                                    | Definition                                                   |
| ------------------------------------------------------------ | ------------------------------------------------------------ |
| Add item to list                                             | `add(List<T>, T) => List<T>`                               |
| Decimal Division                                             | See the [decimal `divide` function](https://substrait.io/extensions/functions_arithmetic_decimal/#divide) for the bounded return type. |
| Select a subset of map keys based on a regular expression (requires stringlike keys) | `extract_values(regex:string, map:Map<K,V>) => List<V> WHERE K IN [STRING, VARCHAR<N>, FIXEDCHAR<N>]` |
| Concatenate two fixed sized character strings                | `concat(FIXEDCHAR<A>, FIXEDCHAR<B>) => FIXEDCHAR<A+B>`       |
| Make a struct of a set of fields and a struct definition.    | `make_struct(<type> T, K...) => T`                           |
